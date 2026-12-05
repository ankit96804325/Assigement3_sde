from datetime import date, datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field


# ---- Auth ----
class LoginRequest(BaseModel):
    email: str
    password: str


class PackageOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    is_global: bool = False

    class Config:
        from_attributes = True


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    packages: List[PackageOut] = []
    created_at: datetime

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreateRequest(BaseModel):
    email: str
    full_name: str
    password: str = Field(min_length=6)
    role: str = Field(pattern="^(ADMIN|ENGINEER|HEAD_OFFICE)$")
    package_ids: List[int] = []


class PackageAssignRequest(BaseModel):
    user_id: int
    package_ids: List[int]


# ---- Documents ----
class DocumentVersionOut(BaseModel):
    id: int
    document_id: int
    version_number: int
    version_label: str
    file_name: str
    file_size: int
    page_count: int
    status: str
    error_message: Optional[str] = None
    is_active: bool
    created_at: datetime
    activated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class AmendmentOut(BaseModel):
    id: int
    circular_document_id: int
    target_document_id: Optional[int] = None
    target_document_name: Optional[str] = None
    amended_clause_number: str
    amendment_effective_date: date
    amendment_description: str
    supersedes_previous: bool

    class Config:
        from_attributes = True


class DocumentOut(BaseModel):
    id: int
    name: str
    document_type: str
    description: Optional[str] = None
    package_id: int
    package_name: str
    issue_date: Optional[date] = None
    effective_date: Optional[date] = None
    authority_rank: int
    is_active: bool
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    active_version: Optional[DocumentVersionOut] = None
    latest_version: Optional[DocumentVersionOut] = None
    versions: List[DocumentVersionOut] = []
    amendments_made: List[AmendmentOut] = []


class DocumentUpdateRequest(BaseModel):
    name: Optional[str] = None
    document_type: Optional[str] = None
    description: Optional[str] = None
    package_id: Optional[int] = None
    issue_date: Optional[date] = None
    effective_date: Optional[date] = None
    authority_rank: Optional[int] = None
    is_active: Optional[bool] = None


class IndexingJobOut(BaseModel):
    id: int
    document_id: int
    document_name: str
    version_id: int
    version_label: str
    status: str
    attempts: int
    max_retries: int
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime


# ---- Chat & Citations ----
class CitationOut(BaseModel):
    document_id: int
    version_id: int
    document_name: str
    document_type: str
    package_name: str
    page_number: int
    clause_number: Optional[str] = None
    clause_heading: Optional[str] = None
    passage: str
    score: float
    bbox: Optional[List[float]] = None  # [x0, y0, x1, y1]
    page_width: Optional[float] = None
    page_height: Optional[float] = None
    is_amendment: bool = False
    is_superseded: bool = False
    effective_date: Optional[str] = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[int] = None
    as_on_date: Optional[date] = None
    variant: Optional[str] = None  # Override A, B, C, D if provided
    stream: bool = False


class ChatMessageOut(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    citations: List[CitationOut] = []
    variant_used: Optional[str] = None
    as_on_date: Optional[date] = None
    has_answer: Optional[bool] = None
    created_at: datetime


class ConversationOut(BaseModel):
    id: int
    title: str
    as_on_date: Optional[date] = None
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessageOut] = []


class FeedbackRequest(BaseModel):
    message_id: int
    rating: int = Field(ge=-1, le=1)
    comment: Optional[str] = None


# ---- Settings ----
class SystemSettingsOut(BaseModel):
    llm_provider: str
    llm_model: str
    llm_base_url: str
    ollama_base_url: str
    llm_api_key_set: bool
    assignment_variant: str
    retrieval_top_k: int
    retrieval_score_threshold: float
    demo_mode: bool


class SystemSettingsUpdate(BaseModel):
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    llm_api_key: Optional[str] = None
    llm_base_url: Optional[str] = None
    ollama_base_url: Optional[str] = None
    assignment_variant: Optional[str] = Field(default=None, pattern="^[ABCD]$")
    retrieval_top_k: Optional[int] = Field(default=None, ge=1, le=30)
    retrieval_score_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
