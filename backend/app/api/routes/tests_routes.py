"""Automated unit test generation and sandboxed test execution routes."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import Repository, SourceFile, TestCase, TestExecutionResult, User
from app.schemas.schemas import TestGenerateRequest, TestRunRequest
from app.security.audit import record_audit_event
from app.security.deps import get_authorized_repository, get_current_user
from app.services.test_service import test_service

router = APIRouter(prefix="/api/tests", tags=["Automated Test Generation"])


@router.get("/repositories/{repo_id}")
def list_generated_tests(
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List generated test suites and their latest actual execution results."""
    cases = (
        db.query(TestCase)
        .filter(TestCase.repository_id == repo.id)
        .order_by(TestCase.created_at.desc())
        .all()
    )
    output: list[dict[str, Any]] = []
    for tc in cases:
        latest_exec = (
            db.query(TestExecutionResult)
            .filter(TestExecutionResult.test_case_id == tc.id)
            .order_by(TestExecutionResult.executed_at.desc())
            .first()
        )
        output.append(
            {
                "id": tc.id,
                "file_path": tc.file_path,
                "target_symbol": tc.target_symbol,
                "framework": tc.framework,
                "test_category": tc.test_category,
                "test_file_path": tc.test_file_path,
                "test_code": tc.test_code,
                "status": tc.status,
                "created_at": tc.created_at,
                "latest_execution": (
                    {
                        "id": latest_exec.id,
                        "execution_mode": latest_exec.execution_mode,
                        "status": latest_exec.status,
                        "passed_count": latest_exec.passed_count,
                        "failed_count": latest_exec.failed_count,
                        "skipped_count": latest_exec.skipped_count,
                        "duration_ms": latest_exec.duration_ms,
                        "stdout": latest_exec.stdout,
                        "stderr": latest_exec.stderr,
                        "executed_at": latest_exec.executed_at,
                    }
                    if latest_exec
                    else None
                ),
            }
        )
    return output


@router.post("/repositories/{repo_id}/generate")
def generate_tests(
    payload: TestGenerateRequest,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Generate unit tests (Pytest or Vitest/Jest) for a source file or symbol."""
    sf = (
        db.query(SourceFile)
        .filter(SourceFile.repository_id == repo.id, SourceFile.file_path == payload.file_path)
        .first()
    )
    if not sf:
        raise HTTPException(status_code=404, detail="Source file not found in repository")

    tc = test_service.generate_tests_for_file(
        db,
        repo,
        sf,
        target_symbol=payload.target_symbol,
        framework=payload.framework,
        requested_provider=payload.llm_provider,
    )
    return {
        "id": tc.id,
        "file_path": tc.file_path,
        "target_symbol": tc.target_symbol,
        "framework": tc.framework,
        "test_file_path": tc.test_file_path,
        "test_code": tc.test_code,
        "status": tc.status,
        "note": "Test suite generated. Review carefully and provide explicit approval before executing.",
    }


@router.post("/repositories/{repo_id}/execute")
def execute_generated_test(
    payload: TestRunRequest,
    request: Request,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Execute a generated test case inside an isolated sandbox with explicit user approval."""
    if not payload.user_approved_execution:
        raise HTTPException(
            status_code=400,
            detail="Explicit user_approved_execution=true is required before running repository code.",
        )
    tc = (
        db.query(TestCase)
        .filter(TestCase.id == payload.test_case_id, TestCase.repository_id == repo.id)
        .first()
    )
    if not tc:
        raise HTTPException(status_code=404, detail="Test case not found")

    result = test_service.execute_test_case(
        db, repo, tc, user_approved=payload.user_approved_execution
    )
    record_audit_event(
        db,
        action="tests.execute",
        resource_type="test_case",
        resource_id=tc.id,
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        details={"status": result.status, "execution_mode": result.execution_mode},
    )
    return {
        "id": result.id,
        "test_case_id": tc.id,
        "execution_mode": result.execution_mode,
        "status": result.status,
        "passed_count": result.passed_count,
        "failed_count": result.failed_count,
        "skipped_count": result.skipped_count,
        "duration_ms": result.duration_ms,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "executed_at": result.executed_at,
    }
