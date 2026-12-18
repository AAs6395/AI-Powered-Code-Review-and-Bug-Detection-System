"""LangGraph multi-agent code review orchestrator coordinating 10 specialized agents."""

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.models.entities import (
    AgentExecutionLog,
    CodeChunk,
    CodeIssue,
    Repository,
    ReviewSession,
    SecurityFinding,
    SourceFile,
    SuggestedPatch,
)
from app.security.prompt_guard import wrap_untrusted_code
from app.security.secret_redactor import redact_secrets
from app.services.llm_provider import llm_provider
from app.services.patch_service import create_unified_diff
from app.services.quality_service import compute_quality_score
from app.services.static_analyzer import NormalizedFinding, static_analyzer
from app.services.test_service import test_service


class ReviewWorkflowState(TypedDict, total=False):
    repository_id: int
    review_session_id: int
    requested_provider: str
    include_ai_review: bool
    generate_patches: bool
    generate_tests: bool
    repo_path: str
    files: list[dict[str, Any]]
    chunks_summary: list[dict[str, Any]]
    repo_architecture_notes: str
    static_findings: list[NormalizedFinding]
    ai_findings: list[NormalizedFinding]
    verified_findings: list[NormalizedFinding]
    patches: list[dict[str, Any]]
    doc_suggestions: list[dict[str, Any]]
    avg_complexity: float
    maintainability_index: float
    tools_executed: list[str]
    agent_logs: list[dict[str, Any]]
    active_provider: str
    quality_score: float
    final_summary: str


class MultiAgentReviewOrchestrator:
    """Builds and runs the LangGraph multi-agent review pipeline."""

    def __init__(self) -> None:
        self._graph = self._build_graph()

    def _build_graph(self):
        workflow = StateGraph(ReviewWorkflowState)
        workflow.add_node("SupervisorInit", self._supervisor_init)
        workflow.add_node("RepositoryAnalysisAgent", self._repository_analysis_agent)
        workflow.add_node("StaticAnalysisAgent", self._static_analysis_agent)
        workflow.add_node("CodeReviewAgent", self._code_review_agent)
        workflow.add_node("SecurityReviewAgent", self._security_review_agent)
        workflow.add_node("BugAnalysisAgent", self._bug_analysis_agent)
        workflow.add_node("RefactoringAgent", self._refactoring_agent)
        workflow.add_node("TestGenerationAgent", self._test_generation_agent)
        workflow.add_node("DocumentationAgent", self._documentation_agent)
        workflow.add_node("VerificationAgent", self._verification_agent)
        workflow.add_node("SupervisorFinalize", self._supervisor_finalize)

        workflow.set_entry_point("SupervisorInit")
        workflow.add_edge("SupervisorInit", "RepositoryAnalysisAgent")
        workflow.add_edge("RepositoryAnalysisAgent", "StaticAnalysisAgent")
        workflow.add_edge("StaticAnalysisAgent", "CodeReviewAgent")
        workflow.add_edge("CodeReviewAgent", "SecurityReviewAgent")
        workflow.add_edge("SecurityReviewAgent", "BugAnalysisAgent")
        workflow.add_edge("BugAnalysisAgent", "RefactoringAgent")
        workflow.add_edge("RefactoringAgent", "TestGenerationAgent")
        workflow.add_edge("TestGenerationAgent", "DocumentationAgent")
        workflow.add_edge("DocumentationAgent", "VerificationAgent")
        workflow.add_edge("VerificationAgent", "SupervisorFinalize")
        workflow.add_edge("SupervisorFinalize", END)
        return workflow.compile()

    def run_review(
        self,
        db: Session,
        repo: Repository,
        *,
        user_id: int,
        requested_provider: str = "auto",
        include_ai_review: bool = True,
        generate_patches: bool = True,
        generate_tests: bool = False,
        trigger_source: str = "manual",
    ) -> ReviewSession:
        """Execute the full multi-agent workflow and persist all findings, patches, and agent traces."""
        source_files = db.query(SourceFile).filter(SourceFile.repository_id == repo.id).all()
        chunks = db.query(CodeChunk).filter(CodeChunk.repository_id == repo.id).all()
        resolved_provider = llm_provider.resolve_provider(requested_provider)

        session = ReviewSession(
            repository_id=repo.id,
            triggered_by_user_id=user_id,
            branch_name=repo.selected_branch,
            commit_sha=repo.last_commit_sha,
            trigger_source=trigger_source,
            status="running",
            llm_provider=resolved_provider,
            total_files_analyzed=len(source_files),
            started_at=datetime.now(timezone.utc),
        )
        db.add(session)
        db.commit()
        db.refresh(session)

        initial_state: ReviewWorkflowState = {
            "repository_id": repo.id,
            "review_session_id": session.id,
            "requested_provider": requested_provider,
            "active_provider": resolved_provider,
            "include_ai_review": include_ai_review,
            "generate_patches": generate_patches,
            "generate_tests": generate_tests,
            "repo_path": repo.local_path,
            "files": [
                {
                    "id": sf.id,
                    "file_path": sf.file_path,
                    "language": sf.language,
                    "loc": sf.loc,
                    "content": sf.content,
                }
                for sf in source_files
            ],
            "chunks_summary": [
                {
                    "file_path": c.file_path,
                    "symbol_name": c.symbol_name,
                    "symbol_type": c.symbol_type,
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "docstring": bool(c.docstring),
                    "calls": c.calls_json,
                    "imports": c.imports_json,
                }
                for c in chunks
            ],
            "static_findings": [],
            "ai_findings": [],
            "verified_findings": [],
            "patches": [],
            "doc_suggestions": [],
            "agent_logs": [],
        }

        final_state = self._graph.invoke(initial_state)

        # Persist verified findings into CodeIssue and SecurityFinding tables
        all_findings: list[NormalizedFinding] = final_state.get("verified_findings", [])
        sev_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Informational": 0}
        sec_counts = {"Critical": 0, "High": 0, "Medium": 0}
        issue_map_for_patches: dict[tuple[str, int], int] = {}

        for f in all_findings:
            sev = f.severity if f.severity in sev_counts else "Medium"
            sev_counts[sev] += 1
            issue = CodeIssue(
                review_session_id=session.id,
                repository_id=repo.id,
                file_path=f.file_path,
                line_number=f.line_number,
                end_line=f.end_line,
                title=redact_secrets(f.title)[0][:290],
                description=redact_secrets(f.description)[0],
                severity=sev,
                category=f.category,
                detection_method=f.detection_method,
                tool_name=f.tool_name,
                rule_id=f.rule_id,
                confidence=f.confidence,
                explanation=redact_secrets(f.explanation)[0],
                recommended_solution=redact_secrets(f.recommended_solution)[0],
                suggested_code_change=f.suggested_code_change,
                is_verified_by_agent=True,
                status="open",
            )
            db.add(issue)
            db.flush()
            issue_map_for_patches[(f.file_path, f.line_number)] = issue.id

            if f.category == "security" or f.is_secret_leak:
                if sev in sec_counts:
                    sec_counts[sev] += 1
                db.add(
                    SecurityFinding(
                        review_session_id=session.id,
                        repository_id=repo.id,
                        file_path=f.file_path,
                        line_number=f.line_number,
                        end_line=f.end_line,
                        title=redact_secrets(f.title)[0][:290],
                        description=redact_secrets(f.description)[0],
                        severity=sev,
                        cwe_id=f.cwe_id,
                        owasp_category=f.owasp_category,
                        detection_method=f.detection_method,
                        tool_name=f.tool_name,
                        rule_id=f.rule_id,
                        confidence=f.confidence,
                        redacted_snippet=redact_secrets(f.redacted_snippet or "")[0],
                        remediation=redact_secrets(f.recommended_solution)[0],
                        is_secret_leak=f.is_secret_leak,
                    )
                )

        # Persist proposed patches (pending explicit human approval)
        for p in final_state.get("patches", []):
            db.add(
                SuggestedPatch(
                    review_session_id=session.id,
                    repository_id=repo.id,
                    issue_id=issue_map_for_patches.get((p["file_path"], p.get("line_number", 1))),
                    file_path=p["file_path"],
                    title=p["title"],
                    description=p["description"],
                    original_code=p["original_code"],
                    patched_code=p["patched_code"],
                    unified_diff=p["unified_diff"],
                    approval_status="pending",
                )
            )

        # Persist optional tests generated by TestGenerationAgent
        if generate_tests:
            for sf in source_files[:3]:
                test_service.generate_tests_for_file(
                    db,
                    repo,
                    sf,
                    requested_provider=requested_provider,
                    review_session_id=session.id,
                )

        # Persist agent execution logs
        for idx, log_item in enumerate(final_state.get("agent_logs", []), start=1):
            db.add(
                AgentExecutionLog(
                    review_session_id=session.id,
                    agent_name=log_item["agent_name"],
                    step_order=idx,
                    status=log_item["status"],
                    input_summary=log_item["input_summary"],
                    output_summary=log_item["output_summary"],
                    provider=log_item.get("provider", resolved_provider),
                    model_name=log_item.get("model_name", "deterministic"),
                    token_usage=log_item.get("token_usage", 0),
                    duration_ms=log_item.get("duration_ms", 0),
                )
            )

        score_info = compute_quality_score(
            total_loc=repo.total_loc,
            critical_count=sev_counts["Critical"],
            high_count=sev_counts["High"],
            medium_count=sev_counts["Medium"],
            low_count=sev_counts["Low"],
            avg_complexity=final_state.get("avg_complexity", 1.0),
            security_critical=sec_counts["Critical"],
            security_high=sec_counts["High"],
            security_medium=sec_counts["Medium"],
        )

        session.quality_score = score_info["score"]
        session.total_issues = len(all_findings)
        session.critical_count = sev_counts["Critical"]
        session.high_count = sev_counts["High"]
        session.medium_count = sev_counts["Medium"]
        session.low_count = sev_counts["Low"]
        session.info_count = sev_counts["Informational"]
        session.avg_complexity = final_state.get("avg_complexity", 1.0)
        session.maintainability_index = final_state.get("maintainability_index", 85.0)
        session.summary = final_state.get("final_summary", "")
        session.status = "completed"
        session.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(session)
        return session

    def _log_step(
        self,
        state: ReviewWorkflowState,
        agent_name: str,
        input_summary: str,
        output_summary: str,
        duration_ms: int,
        provider: str = "deterministic",
        model_name: str = "rule-engine",
        token_usage: int = 0,
        status: str = "completed",
    ) -> list[dict[str, Any]]:
        logs = list(state.get("agent_logs", []))
        logs.append(
            {
                "agent_name": agent_name,
                "status": status,
                "input_summary": input_summary,
                "output_summary": output_summary,
                "provider": provider,
                "model_name": model_name,
                "token_usage": token_usage,
                "duration_ms": duration_ms,
            }
        )
        return logs

    def _supervisor_init(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        files = state.get("files", [])
        return {
            "agent_logs": self._log_step(
                state,
                "SupervisorAgent(Init)",
                f"Planning multi-agent review for {len(files)} file(s)",
                f"Initialized LangGraph workflow using provider '{state.get('active_provider')}'",
                int((time.perf_counter() - t0) * 1000),
            )
        }

    def _repository_analysis_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        files = state.get("files", [])
        chunks = state.get("chunks_summary", [])
        lang_counts: dict[str, int] = {}
        for f in files:
            lang_counts[f["language"]] = lang_counts.get(f["language"], 0) + 1
        top_files = sorted(files, key=lambda x: x["loc"], reverse=True)[:5]
        notes = (
            f"Repository contains {len(files)} source files ({lang_counts}) and "
            f"{len(chunks)} AST/Tree-sitter symbol chunks. "
            f"Largest modules: {', '.join(f['file_path'] for f in top_files)}."
        )
        return {
            "repo_architecture_notes": notes,
            "agent_logs": self._log_step(
                state,
                "RepositoryAnalysisAgent",
                f"Analyzing {len(files)} files and {len(chunks)} symbol chunks",
                notes,
                int((time.perf_counter() - t0) * 1000),
            ),
        }

    def _static_analysis_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        repo_path = Path(state["repo_path"])
        tuples = [(f["file_path"], f["language"], f["content"]) for f in state.get("files", [])]
        report = static_analyzer.analyze_directory(repo_path, tuples)
        return {
            "static_findings": report.findings,
            "avg_complexity": report.avg_complexity,
            "maintainability_index": report.maintainability_index,
            "tools_executed": report.tools_executed,
            "agent_logs": self._log_step(
                state,
                "StaticAnalysisAgent",
                f"Running static tools on {len(tuples)} files",
                f"Executed {', '.join(report.tools_executed)}; found {len(report.findings)} deterministic findings.",
                int((time.perf_counter() - t0) * 1000),
            ),
        }

    def _code_review_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if not state.get("include_ai_review", True):
            return {
                "agent_logs": self._log_step(
                    state, "CodeReviewAgent", "Skipped", "AI review disabled", 0, status="skipped"
                )
            }

        ai_findings = list(state.get("ai_findings", []))
        files = state.get("files", [])
        tokens_used = 0
        provider_used = state.get("active_provider", "local_heuristic")
        model_used = "deterministic-review"

        # Heuristic + LLM review on top files
        for f in files[:4]:
            lines = f["content"].splitlines()
            if len(lines) > 250:
                ai_findings.append(
                    NormalizedFinding(
                        file_path=f["file_path"],
                        line_number=1,
                        end_line=len(lines),
                        title=f"Large module ({len(lines)} lines) could be modularized",
                        description=f"'{f['file_path']}' spans {len(lines)} lines; splitting concerns improves readability and testability.",
                        severity="Informational",
                        category="maintainability",
                        detection_method="ai_review",
                        tool_name="CodeReviewAgent",
                        rule_id="AI-MODULARITY",
                        confidence=0.82,
                        explanation="Large monolithic modules mix responsibilities and increase merge conflicts.",
                        recommended_solution="Separate domain logic, IO/persistence, and validation helpers into dedicated modules.",
                    )
                )

            if provider_used != "local_heuristic":
                redacted, _ = redact_secrets(f["content"][:2500])
                wrapped = wrap_untrusted_code(f["file_path"], redacted)
                resp = llm_provider.generate(
                    system_prompt=(
                        "You are CodeReviewAgent. Identify up to 2 concrete code-quality or maintainability issues "
                        "present in the code. Return JSON array of {line_number, title, severity, explanation, solution}. "
                        "Severity must be High, Medium, Low, or Informational."
                    ),
                    user_prompt=wrapped,
                    requested_provider=state.get("requested_provider", "auto"),
                    fallback_content="[]",
                )
                tokens_used += resp.token_usage
                provider_used = resp.provider
                model_used = resp.model_name
                ai_findings.extend(
                    self._parse_llm_findings(resp.content, f["file_path"], "code_quality", "CodeReviewAgent")
                )

        return {
            "ai_findings": ai_findings,
            "agent_logs": self._log_step(
                state,
                "CodeReviewAgent",
                f"Reviewing quality across {len(files)} files",
                f"Produced {len(ai_findings)} AI code quality finding(s).",
                int((time.perf_counter() - t0) * 1000),
                provider=provider_used,
                model_name=model_used,
                token_usage=tokens_used,
            ),
        }

    def _security_review_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if not state.get("include_ai_review", True):
            return {
                "agent_logs": self._log_step(
                    state, "SecurityReviewAgent", "Skipped", "AI review disabled", 0, status="skipped"
                )
            }

        ai_findings = list(state.get("ai_findings", []))
        added = 0
        for f in state.get("files", []):
            content = f["content"]
            for idx, line in enumerate(content.splitlines(), start=1):
                if re.search(r"(?i)cors\([^)]*\*|allow_origins\s*=\s*\[\s*['\"]\*['\"]\s*\]", line):
                    ai_findings.append(
                        NormalizedFinding(
                            file_path=f["file_path"],
                            line_number=idx,
                            end_line=idx,
                            title="Wildcard CORS origin configuration ('*')",
                            description="Allowing all origins ('*') in CORS configuration weakens cross-origin isolation.",
                            severity="Medium",
                            category="security",
                            detection_method="ai_review",
                            tool_name="SecurityReviewAgent",
                            rule_id="AI-SEC-CORS",
                            confidence=0.86,
                            explanation="Permissive CORS policies allow arbitrary third-party websites to probe authenticated endpoints.",
                            recommended_solution="Restrict CORS allow_origins to explicit trusted frontend domains.",
                            cwe_id="CWE-942",
                            owasp_category="A05:2021-Security Misconfiguration",
                            redacted_snippet=line.strip(),
                        )
                    )
                    added += 1
                if re.search(r"(?i)debug\s*=\s*True", line) and f["language"] == "python":
                    ai_findings.append(
                        NormalizedFinding(
                            file_path=f["file_path"],
                            line_number=idx,
                            end_line=idx,
                            title="Debug mode enabled in application code",
                            description="Running with debug=True in production can expose stack traces and interactive consoles.",
                            severity="Medium",
                            category="security",
                            detection_method="ai_review",
                            tool_name="SecurityReviewAgent",
                            rule_id="AI-SEC-DEBUG",
                            confidence=0.8,
                            explanation="Debug responses leak internal file paths, configuration, and variable values.",
                            recommended_solution="Control debug mode via environment configuration defaulting to False.",
                            cwe_id="CWE-489",
                            owasp_category="A05:2021-Security Misconfiguration",
                            redacted_snippet=line.strip(),
                        )
                    )
                    added += 1

        return {
            "ai_findings": ai_findings,
            "agent_logs": self._log_step(
                state,
                "SecurityReviewAgent",
                "Reviewing security posture and configuration patterns",
                f"Added {added} AI security finding(s) complementing Bandit/SecretRedactor.",
                int((time.perf_counter() - t0) * 1000),
            ),
        }

    def _bug_analysis_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if not state.get("include_ai_review", True):
            return {
                "agent_logs": self._log_step(
                    state, "BugAnalysisAgent", "Skipped", "AI review disabled", 0, status="skipped"
                )
            }

        ai_findings = list(state.get("ai_findings", []))
        added = 0
        for f in state.get("files", []):
            lines = f["content"].splitlines()
            for idx, line in enumerate(lines, start=1):
                if re.search(r"\b==\s*None\b|\b!=\s*None\b", line) and f["language"] == "python":
                    ai_findings.append(
                        NormalizedFinding(
                            file_path=f["file_path"],
                            line_number=idx,
                            end_line=idx,
                            title="Non-idiomatic None comparison (== None / != None)",
                            description="Using equality operators with None can invoke custom __eq__ implementations unexpectedly.",
                            severity="Low",
                            category="bug",
                            detection_method="ai_review",
                            tool_name="BugAnalysisAgent",
                            rule_id="AI-BUG-NONE-CMP",
                            confidence=0.88,
                            explanation="Identity comparison ('is None' / 'is not None') is safer and PEP 8 compliant.",
                            recommended_solution="Replace '== None' with 'is None' and '!= None' with 'is not None'.",
                            suggested_code_change=line.replace("== None", "is None").replace("!= None", "is not None"),
                        )
                    )
                    added += 1
                if re.search(r"/\s*0\b", line) and not line.strip().startswith(("#", "//")):
                    ai_findings.append(
                        NormalizedFinding(
                            file_path=f["file_path"],
                            line_number=idx,
                            end_line=idx,
                            title="Literal division by zero",
                            description="Expression divides by literal 0, which raises ZeroDivisionError or yields Infinity.",
                            severity="High",
                            category="bug",
                            detection_method="ai_review",
                            tool_name="BugAnalysisAgent",
                            rule_id="AI-BUG-DIV-ZERO",
                            confidence=0.9,
                            explanation="Unchecked division by zero crashes execution paths at runtime.",
                            recommended_solution="Guard divisor against zero before performing division.",
                        )
                    )
                    added += 1

        return {
            "ai_findings": ai_findings,
            "agent_logs": self._log_step(
                state,
                "BugAnalysisAgent",
                "Scanning for logic and runtime edge-case bugs",
                f"Identified {added} potential bug(s).",
                int((time.perf_counter() - t0) * 1000),
            ),
        }

    def _refactoring_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if not state.get("generate_patches", True):
            return {
                "agent_logs": self._log_step(
                    state, "RefactoringAgent", "Skipped", "Patch generation disabled", 0, status="skipped"
                )
            }

        patches: list[dict[str, Any]] = []
        files_by_path = {f["file_path"]: f for f in state.get("files", [])}
        all_candidates = list(state.get("static_findings", [])) + list(state.get("ai_findings", []))

        seen_files: set[str] = set()
        for finding in all_candidates:
            if finding.file_path in seen_files or finding.file_path not in files_by_path:
                continue
            fobj = files_by_path[finding.file_path]
            orig = fobj["content"]
            patched = self._apply_safe_refactor_heuristic(orig, fobj["language"], finding)
            if patched and patched != orig:
                diff = create_unified_diff(finding.file_path, orig, patched)
                patches.append(
                    {
                        "file_path": finding.file_path,
                        "line_number": finding.line_number,
                        "title": f"Fix: {finding.title[:120]}",
                        "description": finding.recommended_solution,
                        "original_code": orig,
                        "patched_code": patched,
                        "unified_diff": diff,
                    }
                )
                seen_files.add(finding.file_path)

        return {
            "patches": patches,
            "agent_logs": self._log_step(
                state,
                "RefactoringAgent",
                f"Evaluating {len(all_candidates)} findings for unified diff patches",
                f"Generated {len(patches)} unified diff patch proposal(s) awaiting human approval.",
                int((time.perf_counter() - t0) * 1000),
            ),
        }

    def _apply_safe_refactor_heuristic(
        self, original: str, language: str, finding: NormalizedFinding
    ) -> str | None:
        lines = original.splitlines()
        idx = finding.line_number - 1
        if idx < 0 or idx >= len(lines):
            return None

        line = lines[idx]
        updated_line = line
        if language == "python":
            if "except:" in line and "except Exception:" not in line:
                updated_line = line.replace("except:", "except Exception as exc:")
            elif "== None" in line:
                updated_line = line.replace("== None", "is None")
            elif "!= None" in line:
                updated_line = line.replace("!= None", "is not None")
            elif "hashlib.md5(" in line:
                updated_line = line.replace("hashlib.md5(", "hashlib.sha256(")
            elif "verify=False" in line:
                updated_line = line.replace("verify=False", "verify=True")
        elif language in ("javascript", "typescript"):
            if " == " in line and "===" not in line:
                updated_line = line.replace(" == ", " === ")
            elif "rejectUnauthorized: false" in line:
                updated_line = line.replace("rejectUnauthorized: false", "rejectUnauthorized: true")

        if updated_line == line:
            return None
        new_lines = list(lines)
        new_lines[idx] = updated_line
        return "\n".join(new_lines) + ("\n" if original.endswith("\n") else "")

    def _test_generation_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        enabled = state.get("generate_tests", False)
        return {
            "agent_logs": self._log_step(
                state,
                "TestGenerationAgent",
                f"generate_tests={enabled}",
                "Prepared test generation targets" if enabled else "Deferred to on-demand workspace",
                int((time.perf_counter() - t0) * 1000),
                status="completed" if enabled else "skipped",
            )
        }

    def _documentation_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        chunks = state.get("chunks_summary", [])
        undocumented = [
            c
            for c in chunks
            if c["symbol_type"] in ("function", "class", "method") and not c.get("docstring")
        ]
        suggestions = [
            {
                "file_path": c["file_path"],
                "symbol_name": c["symbol_name"],
                "line": c["start_line"],
                "recommendation": f"Add docstring/JSDoc describing parameters and return value for '{c['symbol_name']}'.",
            }
            for c in undocumented[:10]
        ]
        return {
            "doc_suggestions": suggestions,
            "agent_logs": self._log_step(
                state,
                "DocumentationAgent",
                f"Checking documentation coverage across {len(chunks)} symbol(s)",
                f"Found {len(undocumented)} undocumented symbol(s); prepared {len(suggestions)} doc recommendations.",
                int((time.perf_counter() - t0) * 1000),
            ),
        }

    def _verification_agent(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        files_map = {f["file_path"]: f["content"].splitlines() for f in state.get("files", [])}
        static_list = list(state.get("static_findings", []))
        ai_list = list(state.get("ai_findings", []))

        verified: list[NormalizedFinding] = list(static_list)
        dropped = 0
        for item in ai_list:
            file_lines = files_map.get(item.file_path)
            if not file_lines or item.line_number < 1 or item.line_number > len(file_lines):
                dropped += 1
                continue
            verified.append(item)

        return {
            "verified_findings": verified,
            "agent_logs": self._log_step(
                state,
                "VerificationAgent",
                f"Verifying {len(static_list)} static + {len(ai_list)} AI findings against source AST/lines",
                f"Verified {len(verified)} total finding(s); filtered {dropped} ungrounded AI claim(s).",
                int((time.perf_counter() - t0) * 1000),
            ),
        }

    def _supervisor_finalize(self, state: ReviewWorkflowState) -> dict[str, Any]:
        t0 = time.perf_counter()
        verified = state.get("verified_findings", [])
        static_count = sum(1 for f in verified if f.detection_method == "static_analysis")
        ai_count = sum(1 for f in verified if f.detection_method == "ai_review")
        patches_count = len(state.get("patches", []))
        summary = (
            f"Multi-agent review completed across {len(state.get('files', []))} file(s). "
            f"Confirmed Static Analysis findings: {static_count}; "
            f"Verified AI Review findings: {ai_count}; "
            f"Proposed Unified Diff patches (pending approval): {patches_count}. "
            f"Tools executed: {', '.join(state.get('tools_executed', []))}."
        )
        return {
            "final_summary": summary,
            "agent_logs": self._log_step(
                state,
                "SupervisorAgent(Finalize)",
                "Aggregating verified static and AI findings",
                summary,
                int((time.perf_counter() - t0) * 1000),
            ),
        }

    @staticmethod
    def _parse_llm_findings(
        raw_text: str, file_path: str, category: str, tool_name: str
    ) -> list[NormalizedFinding]:
        match = re.search(r"\[[\s\S]*\]", raw_text)
        if not match:
            return []
        try:
            items = json.loads(match.group(0))
        except Exception:
            return []
        findings: list[NormalizedFinding] = []
        valid_sevs = {"Critical", "High", "Medium", "Low", "Informational"}
        for item in items[:3]:
            if not isinstance(item, dict):
                continue
            sev = item.get("severity", "Medium")
            if sev not in valid_sevs:
                sev = "Medium"
            line_no = int(item.get("line_number", 1) or 1)
            findings.append(
                NormalizedFinding(
                    file_path=file_path,
                    line_number=line_no,
                    end_line=line_no,
                    title=str(item.get("title", "AI Review Suggestion"))[:250],
                    description=str(item.get("explanation", "AI-detected potential improvement")),
                    severity=sev,
                    category=category,
                    detection_method="ai_review",
                    tool_name=tool_name,
                    rule_id="AI-REVIEW",
                    confidence=0.75,
                    explanation=str(item.get("explanation", "")),
                    recommended_solution=str(item.get("solution", "Review and refactor accordingly.")),
                )
            )
        return findings


review_orchestrator = MultiAgentReviewOrchestrator()
