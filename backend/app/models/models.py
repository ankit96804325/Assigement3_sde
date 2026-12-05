from datetime import datetime, date, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(512), nullable=False)
    role = Column(String(32), nullable=False, default="ENGINEER", index=True)  # ADMIN, ENGINEER, HEAD_OFFICE
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    package_assignments = relationship("UserPackage", back_populates="user", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")
    feedbacks = relationship("Feedback", back_populates="user", cascade="all, delete-orphan")


class Package(Base):
    __tablename__ = "packages"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)  # Package 1, Package 2, Package 3, ALL
    description = Column(Text, nullable=True)
    is_global = Column(Boolean, nullable=False, default=False)  # True for "ALL"
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user_assignments = relationship("UserPackage", back_populates="package", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="package")


class UserPackage(Base):
    __tablename__ = "user_packages"
    __table_args__ = (UniqueConstraint("user_id", "package_id", name="uq_user_package"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    package_id = Column(Integer, ForeignKey("packages.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="package_assignments")
    package = relationship("Package", back_populates="user_assignments")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    document_type = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=True)
    package_id = Column(Integer, ForeignKey("packages.id"), nullable=False, index=True)
    issue_date = Column(Date, nullable=True, index=True)
    effective_date = Column(Date, nullable=True, index=True)
    authority_rank = Column(Integer, nullable=False, default=1)  # Higher or equal rank comparison
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    is_demo = Column(Boolean, nullable=False, default=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    package = relationship("Package", back_populates="documents")
    versions = relationship("DocumentVersion", back_populates="document", cascade="all, delete-orphan", order_by="DocumentVersion.version_number.desc()")
    amendments_made = relationship(
        "DocumentAmendment",
        foreign_keys="DocumentAmendment.circular_document_id",
        back_populates="circular_document",
        cascade="all, delete-orphan",
    )
    amendments_received = relationship(
        "DocumentAmendment",
        foreign_keys="DocumentAmendment.target_document_id",
        back_populates="target_document",
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number", name="uq_doc_version_num"),
        Index("ix_doc_versions_active", "document_id", "is_active"),
    )

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    version_label = Column(String(64), nullable=False, default="1.0")
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(1024), nullable=False)
    file_size = Column(Integer, nullable=False, default=0)
    file_hash = Column(String(128), nullable=True)
    page_count = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="QUEUED", index=True)  # QUEUED, PROCESSING, READY, FAILED
    error_message = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=False, index=True)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    activated_at = Column(DateTime(timezone=True), nullable=True)

    document = relationship("Document", back_populates="versions")
    pages = relationship("DocumentPage", back_populates="version", cascade="all, delete-orphan")
    chunks = relationship("DocumentChunk", back_populates="version", cascade="all, delete-orphan")
    jobs = relationship("IndexingJob", back_populates="version", cascade="all, delete-orphan")


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("version_id", "page_number", name="uq_version_page"),
    )

    id = Column(Integer, primary_key=True, index=True)
    version_id = Column(Integer, ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False, index=True)  # 1-based
    raw_text = Column(Text, nullable=False, default="")
    ocr_text = Column(Text, nullable=True)
    is_scanned = Column(Boolean, nullable=False, default=False)
    width = Column(Float, nullable=False, default=595.0)
    height = Column(Float, nullable=False, default=842.0)
    text_blocks_json = Column(Text, nullable=True)  # JSON list of {text, bbox: [x0,y0,x1,y1], source: pymupdf|ocr}
    tables_json = Column(Text, nullable=True)  # JSON list of extracted tables

    version = relationship("DocumentVersion", back_populates="pages")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_chunks_doc_ver_active", "document_id", "version_id"),
        Index("ix_chunks_clause", "clause_number"),
    )

    id = Column(String(128), primary_key=True)  # Deterministic ID: doc{d}_v{v}_p{p}_c{i}
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id = Column(Integer, ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    package_id = Column(Integer, ForeignKey("packages.id"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False, index=True)  # 1-based
    chunk_index = Column(Integer, nullable=False)
    clause_number = Column(String(64), nullable=True, index=True)
    clause_heading = Column(String(512), nullable=True)
    chunk_type = Column(String(32), nullable=False, default="text")  # text, table, ocr
    content = Column(Text, nullable=False)
    table_json = Column(Text, nullable=True)
    bbox_json = Column(Text, nullable=True)  # JSON [x0, y0, x1, y1] or list of bboxes
    char_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    version = relationship("DocumentVersion", back_populates="chunks")


class DocumentAmendment(Base):
    __tablename__ = "document_amendments"

    id = Column(Integer, primary_key=True, index=True)
    circular_document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    target_document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)
    target_document_name = Column(String(255), nullable=True)
    amended_clause_number = Column(String(64), nullable=False, index=True)
    amendment_effective_date = Column(Date, nullable=False, index=True)
    amendment_description = Column(Text, nullable=False)
    supersedes_previous = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    circular_document = relationship("Document", foreign_keys=[circular_document_id], back_populates="amendments_made")
    target_document = relationship("Document", foreign_keys=[target_document_id], back_populates="amendments_received")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False, default="New Conversation")
    as_on_date = Column(Date, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="conversations")
    messages = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan", order_by="ChatMessage.created_at.asc()")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False)  # user, assistant
    content = Column(Text, nullable=False)
    citations_json = Column(Text, nullable=True)
    variant_used = Column(String(16), nullable=True)
    as_on_date = Column(Date, nullable=True)
    has_answer = Column(Boolean, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation = relationship("Conversation", back_populates="messages")
    feedbacks = relationship("Feedback", back_populates="message", cascade="all, delete-orphan")


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    rating = Column(Integer, nullable=False)  # 1 for thumbs up, -1 for thumbs down
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    message = relationship("ChatMessage", back_populates="feedbacks")
    user = relationship("User", back_populates="feedbacks")


class IndexingJob(Base):
    __tablename__ = "indexing_jobs"
    __table_args__ = (Index("ix_jobs_status_created", "status", "created_at"),)

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id = Column(Integer, ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(32), nullable=False, default="QUEUED", index=True)  # QUEUED, PROCESSING, READY, FAILED
    attempts = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=3)
    error_message = Column(Text, nullable=True)
    worker_id = Column(String(128), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    version = relationship("DocumentVersion", back_populates="jobs")


class EvaluationQuestion(Base):
    __tablename__ = "evaluation_questions"

    id = Column(Integer, primary_key=True, index=True)
    question = Column(Text, nullable=False)
    expected_document = Column(String(255), nullable=False)
    expected_page = Column(Integer, nullable=False)
    expected_package = Column(String(100), nullable=False)
    expected_passage = Column(Text, nullable=False)
    category = Column(String(64), nullable=True, default="general")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(64), nullable=True)
    resource_id = Column(String(64), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key = Column(String(128), primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
