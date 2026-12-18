"""Pydantic v2 request and response schemas for CodeGuard AI."""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, EmailStr, Field


# --- Auth & User ---

class UserRegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    username: str
    full_name: str | None
    role: str
    dark_mode: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UserPreferencesUpdate(BaseModel):
    full_name: str | None = None
    dark_mode: bool | None = None


# --- GitHub ---

class GitHubConnectTokenRequest(BaseModel):
    access_token: str = Field(min_length=10, description="GitHub Personal Access or OAuth Token")


class GitHubOAuthCallbackRequest(BaseModel):
    code: str
    state: str | None = None


class GitHubStatusResponse(BaseModel):
    connected: bool
    github_username: str | None = None
    avatar_url: str | None = None
    token_scope: str | None = None
    oauth_configured: bool = False


class GitHubRepoSummary(BaseModel):
    id: int
    name: str
    full_name: str
    private: bool
    description: str | None = None
    default_branch: str
    html_url: str
    language: str | None = None
    updated_at: str | None = None


class GitHubImportRequest(BaseModel):
    repo_url: str | None = None
    full_name: str | None = None
    branch: str | None = None
    is_private: bool = False


class PullRequestAnalyzeRequest(BaseModel):
    pr_number: int = Field(ge=1)
    pr_title: str = Field(default="Pull Request Review", max_length=300)
    head_branch: str = Field(default="feature", max_length=120)
    base_branch: str = Field(default="main", max_length=120)
    diff_text: str | None = None


class PullRequestApprovalRequest(BaseModel):
    approved: bool
    post_to_github: bool = False
    comment_body: str | None = None


# --- Repositories & Files ---

class RepositoryResponse(BaseModel):
    id: int
    name: str
    full_name: str
    description: str | None
    source_type: str
    github_url: str | None
    is_private: bool
    default_branch: str
    selected_branch: str
    status: str
    file_count: int
    total_loc: int
    last_commit_sha: str | None
    last_indexed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class BranchSwitchRequest(BaseModel):
    branch_name: str = Field(min_length=1, max_length=120)


class SourceFileResponse(BaseModel):
    id: int
    file_path: str
    language: str
    size_bytes: int
    loc: int
    content_hash: str
    indexed_at: datetime

    model_config = {"from_attributes": True}


class SourceFileDetailResponse(SourceFileResponse):
    content: str
    chunks: list[dict[str, Any]] = Field(default_factory=list)


# --- Analysis, Issues, Security & Patches ---

class RunReviewRequest(BaseModel):
    llm_provider: str = Field(
        default="auto",
        pattern=r"^(auto|gemini|openai|ollama|local_heuristic)$",
    )
    include_ai_review: bool = True
    generate_patches: bool = True
    generate_tests: bool = False


class CodeIssueResponse(BaseModel):
    id: int
    review_session_id: int
    repository_id: int
    file_path: str
    line_number: int
    end_line: int
    title: str
    description: str
    severity: str
    category: str
    detection_method: str
    tool_name: str
    rule_id: str | None
    confidence: float
    explanation: str
    recommended_solution: str
    suggested_code_change: str | None
    is_verified_by_agent: bool
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class IssueStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(open|resolved|ignored)$")


class SecurityFindingResponse(BaseModel):
    id: int
    review_session_id: int
    repository_id: int
    file_path: str
    line_number: int
    end_line: int
    title: str
    description: str
    severity: str
    cwe_id: str | None
    owasp_category: str | None
    detection_method: str
    tool_name: str
    rule_id: str | None
    confidence: float
    redacted_snippet: str | None
    remediation: str
    is_secret_leak: bool
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SuggestedPatchResponse(BaseModel):
    id: int
    review_session_id: int
    repository_id: int
    issue_id: int | None
    file_path: str
    title: str
    description: str
    original_code: str
    patched_code: str
    unified_diff: str
    approval_status: str
    approved_at: datetime | None
    applied_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PatchDecisionRequest(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected)$")
    apply_to_workspace: bool = False


class ReviewSessionResponse(BaseModel):
    id: int
    repository_id: int
    branch_name: str
    commit_sha: str | None
    trigger_source: str
    status: str
    llm_provider: str
    quality_score: float
    total_files_analyzed: int
    total_issues: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    info_count: int
    avg_complexity: float
    maintainability_index: float
    summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


# --- RAG & Chat ---

class CodeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=30)
    language: str | None = None
    symbol_type: str | None = None
    file_path_prefix: str | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None
    llm_provider: str = Field(default="auto", pattern=r"^(auto|gemini|openai|ollama|local_heuristic)$")
    language: str | None = None
    top_k: int = Field(default=6, ge=1, le=20)


# --- Tests ---

class TestGenerateRequest(BaseModel):
    file_path: str
    target_symbol: str | None = None
    framework: str | None = None  # auto-detected from language if omitted
    llm_provider: str = Field(default="auto", pattern=r"^(auto|gemini|openai|ollama|local_heuristic)$")


class TestRunRequest(BaseModel):
    test_case_id: int
    user_approved_execution: bool = Field(
        description="Explicit human confirmation required before executing generated tests."
    )
