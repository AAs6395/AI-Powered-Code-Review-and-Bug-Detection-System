"""Transparent code quality scoring formula and PDF/JSON report exporter."""

import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.entities import CodeIssue, Repository, ReviewSession, SecurityFinding
from app.security.secret_redactor import redact_secrets

QUALITY_SCORE_DISCLAIMER = (
    "Internal Project Metric: This CodeGuard Quality Score (0-100) is an internal project heuristic "
    "combining issue density per KLOC, average cyclomatic complexity, and security severity penalties. "
    "It is not an official industry standard."
)


def compute_quality_score(
    *,
    total_loc: int,
    critical_count: int,
    high_count: int,
    medium_count: int,
    low_count: int,
    avg_complexity: float,
    security_critical: int = 0,
    security_high: int = 0,
    security_medium: int = 0,
) -> dict[str, Any]:
    """Compute transparent 0-100 quality score with full factor breakdown."""
    kloc = max(1.0, total_loc / 1000.0)
    raw_issue_weight = (
        10.0 * critical_count + 5.0 * high_count + 2.0 * medium_count + 0.5 * low_count
    )
    issue_penalty = min(60.0, raw_issue_weight / kloc)
    complexity_penalty = min(25.0, max(0.0, (avg_complexity - 5.0) * 2.5))
    security_penalty = min(
        15.0, (4.0 * security_critical) + (2.0 * security_high) + (0.5 * security_medium)
    )
    score = round(max(0.0, 100.0 - issue_penalty - complexity_penalty - security_penalty), 2)

    return {
        "score": score,
        "formula": "100 - min(60, issue_penalty) - min(25, complexity_penalty) - min(15, security_penalty)",
        "disclaimer": QUALITY_SCORE_DISCLAIMER,
        "breakdown": {
            "kloc": round(kloc, 3),
            "issue_penalty": round(issue_penalty, 2),
            "complexity_penalty": round(complexity_penalty, 2),
            "security_penalty": round(security_penalty, 2),
        },
    }


def build_json_report(
    repo: Repository,
    session: ReviewSession,
    issues: list[CodeIssue],
    security_findings: list[SecurityFinding],
) -> dict[str, Any]:
    """Build structured JSON review report with secret redaction enforced."""
    score_meta = compute_quality_score(
        total_loc=repo.total_loc,
        critical_count=session.critical_count,
        high_count=session.high_count,
        medium_count=session.medium_count,
        low_count=session.low_count,
        avg_complexity=session.avg_complexity,
        security_critical=sum(1 for s in security_findings if s.severity == "Critical"),
        security_high=sum(1 for s in security_findings if s.severity == "High"),
        security_medium=sum(1 for s in security_findings if s.severity == "Medium"),
    )
    return {
        "repository": {
            "id": repo.id,
            "name": repo.full_name,
            "branch": session.branch_name,
            "file_count": repo.file_count,
            "total_loc": repo.total_loc,
        },
        "review_session": {
            "id": session.id,
            "status": session.status,
            "llm_provider": session.llm_provider,
            "quality_score": session.quality_score,
            "quality_metric_info": score_meta,
            "avg_complexity": session.avg_complexity,
            "maintainability_index": session.maintainability_index,
            "summary": redact_secrets(session.summary or "")[0],
            "created_at": session.created_at.isoformat(),
        },
        "severity_counts": {
            "Critical": session.critical_count,
            "High": session.high_count,
            "Medium": session.medium_count,
            "Low": session.low_count,
            "Informational": session.info_count,
        },
        "issues": [
            {
                "id": i.id,
                "file_path": i.file_path,
                "line_number": i.line_number,
                "title": redact_secrets(i.title)[0],
                "severity": i.severity,
                "category": i.category,
                "detection_method": i.detection_method,
                "tool_name": i.tool_name,
                "confidence": i.confidence,
                "description": redact_secrets(i.description)[0],
                "recommended_solution": redact_secrets(i.recommended_solution)[0],
                "is_verified_by_agent": i.is_verified_by_agent,
            }
            for i in issues
        ],
        "security_findings": [
            {
                "id": s.id,
                "file_path": s.file_path,
                "line_number": s.line_number,
                "title": s.title,
                "severity": s.severity,
                "cwe_id": s.cwe_id,
                "owasp_category": s.owasp_category,
                "detection_method": s.detection_method,
                "redacted_snippet": redact_secrets(s.redacted_snippet or "")[0],
                "remediation": s.remediation,
            }
            for s in security_findings
        ],
    }


def build_pdf_report(
    repo: Repository,
    session: ReviewSession,
    issues: list[CodeIssue],
    security_findings: list[SecurityFinding],
) -> bytes:
    """Render a professional PDF code review & security report using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, title=f"CodeGuard AI Report - {repo.full_name}")
    styles = getSampleStyleSheet()
    elements: list[Any] = []

    elements.append(Paragraph(f"CodeGuard AI Review Report: {repo.full_name}", styles["Title"]))
    elements.append(Spacer(1, 8))
    elements.append(
        Paragraph(
            f"Branch: {session.branch_name} | Quality Score: {session.quality_score}/100 | "
            f"Files: {repo.file_count} | LOC: {repo.total_loc} | Provider: {session.llm_provider}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(QUALITY_SCORE_DISCLAIMER, styles["Italic"]))
    elements.append(Spacer(1, 12))

    summary_data = [
        ["Metric", "Value"],
        ["Total Issues", str(session.total_issues)],
        ["Critical / High", f"{session.critical_count} / {session.high_count}"],
        ["Medium / Low / Info", f"{session.medium_count} / {session.low_count} / {session.info_count}"],
        ["Avg Cyclomatic Complexity", str(session.avg_complexity)],
        ["Maintainability Index", str(session.maintainability_index)],
        ["Security Findings", str(len(security_findings))],
    ]
    tbl = Table(summary_data, colWidths=[220, 260])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(tbl)
    elements.append(Spacer(1, 14))

    elements.append(Paragraph("Top Detected Issues", styles["Heading2"]))
    for issue in issues[:40]:
        safe_title, _ = redact_secrets(issue.title)
        safe_sol, _ = redact_secrets(issue.recommended_solution)
        elements.append(
            Paragraph(
                f"<b>[{issue.severity}]</b> {issue.file_path}:{issue.line_number} "
                f"({issue.detection_method} / {issue.tool_name}) — {safe_title}",
                styles["Normal"],
            )
        )
        elements.append(Paragraph(f"Fix: {safe_sol}", styles["BodyText"]))
        elements.append(Spacer(1, 6))

    doc.build(elements)
    return buffer.getvalue()
