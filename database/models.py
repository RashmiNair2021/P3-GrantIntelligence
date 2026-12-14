"""SQLAlchemy ORM models for P3 (SQLite in development, PostgreSQL in production)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user")  # user | admin
    full_name: Mapped[str | None] = mapped_column(String(255))
    consent_store_data: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    profiles = relationship("StartupProfile", back_populates="user", cascade="all, delete-orphan")


class StartupProfile(Base):
    __tablename__ = "startup_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str | None] = mapped_column(String(64), index=True)  # guest sessions
    original_text: Mapped[str] = mapped_column(Text)
    original_language: Mapped[str | None] = mapped_column(String(10))
    english_text: Mapped[str] = mapped_column(Text)
    profile: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user = relationship("User", back_populates="profiles")


class FundingAgency(Base):
    __tablename__ = "funding_agencies"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    ministry: Mapped[str | None] = mapped_column(String(255))
    home_url: Mapped[str | None] = mapped_column(String(500))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    opportunities = relationship("FundingOpportunity", back_populates="agency")


class FundingOpportunity(Base):
    __tablename__ = "funding_opportunities"
    __table_args__ = (UniqueConstraint("fingerprint", name="uq_opportunity_fingerprint"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    scheme_id: Mapped[str] = mapped_column(String(128), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))  # dedup key incl. call year
    agency_id: Mapped[int | None] = mapped_column(ForeignKey("funding_agencies.id"))
    scheme_name: Mapped[str] = mapped_column(String(500))
    funding_agency: Mapped[str] = mapped_column(String(255))
    ministry: Mapped[str | None] = mapped_column(String(255))
    call_year: Mapped[int | None] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)  # full FundingSchema payload
    application_status: Mapped[str] = mapped_column(String(40), default="verification_required", index=True)
    opening_date: Mapped[datetime | None] = mapped_column(Date)
    closing_date: Mapped[datetime | None] = mapped_column(Date)
    is_rolling: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    review_status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|rejected
    extraction_confidence: Mapped[float | None] = mapped_column(Float)
    source_url: Mapped[str] = mapped_column(String(1000))
    last_verified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    agency = relationship("FundingAgency", back_populates="opportunities")
    documents = relationship("FundingDocument", back_populates="opportunity", cascade="all, delete-orphan")


class FundingDocument(Base):
    __tablename__ = "funding_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(String(1000))
    title: Mapped[str | None] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    local_path: Mapped[str] = mapped_column(String(1000))
    doc_type: Mapped[str] = mapped_column(String(30), default="guidelines")  # guidelines|corrigendum|extension|withdrawal
    is_scanned: Mapped[bool] = mapped_column(Boolean, default=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    pages: Mapped[list | None] = mapped_column(JSON)  # [{"page": 1, "text": "...", "method": "text|ocr"}]
    tables: Mapped[list | None] = mapped_column(JSON)
    ocr_failed: Mapped[bool] = mapped_column(Boolean, default=False)
    downloaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    opportunity = relationship("FundingOpportunity", back_populates="documents")
    versions = relationship("DocumentVersion", back_populates="document", cascade="all, delete-orphan")


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("funding_documents.id", ondelete="CASCADE"))
    sha256: Mapped[str] = mapped_column(String(64))
    local_path: Mapped[str] = mapped_column(String(1000))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    document = relationship("FundingDocument", back_populates="versions")


class EligibilityRule(Base):
    __tablename__ = "eligibility_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="CASCADE"), index=True)
    criterion: Mapped[str] = mapped_column(String(60))
    requirement: Mapped[dict] = mapped_column(JSON)
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    source_reference: Mapped[dict | None] = mapped_column(JSON)


class EligibilityResult(Base):
    __tablename__ = "eligibility_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("startup_profiles.id", ondelete="CASCADE"), index=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10))
    checks: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ResearchDomain(Base):
    __tablename__ = "research_domains"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    parent: Mapped[str | None] = mapped_column(String(120))
    synonyms: Mapped[list] = mapped_column(JSON, default=list)


class Embedding(Base):
    __tablename__ = "embeddings"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(200))
    chunk_text: Mapped[str] = mapped_column(Text)
    source_reference: Mapped[dict | None] = mapped_column(JSON)
    vector: Mapped[list] = mapped_column(JSON)  # pgvector column used in production via vector_store


class Recommendation(Base):
    __tablename__ = "recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("startup_profiles.id", ondelete="CASCADE"), index=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="CASCADE"))
    relevance_score: Mapped[float] = mapped_column(Float)
    eligibility_status: Mapped[str] = mapped_column(String(10))
    readiness_score: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    breakdown: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SavedOpportunity(Base):
    __tablename__ = "saved_opportunities"
    __table_args__ = (UniqueConstraint("owner_key", "opportunity_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(80), index=True)  # "user:<id>" or "guest:<session>"
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ApplicationTracker(Base):
    __tablename__ = "application_tracker"
    __table_args__ = (UniqueConstraint("owner_key", "opportunity_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(80), index=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="CASCADE"))
    stage: Mapped[str] = mapped_column(String(30), default="Discovered")
    checklist: Mapped[dict] = mapped_column(JSON, default=dict)  # {"document": bool}
    notes: Mapped[str] = mapped_column(Text, default="")
    reminder_days: Mapped[list] = mapped_column(JSON, default=lambda: [30, 15, 7, 3, 1])
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("owner_key", "dedup_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(80), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="SET NULL"))
    dedup_key: Mapped[str] = mapped_column(String(200))
    channels_sent: Mapped[list] = mapped_column(JSON, default=list)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ScraperLog(Base):
    __tablename__ = "scraper_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_code: Mapped[str] = mapped_column(String(32), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|success|partial|failed
    pages_fetched: Mapped[int] = mapped_column(Integer, default=0)
    calls_found: Mapped[int] = mapped_column(Integer, default=0)
    new_calls: Mapped[int] = mapped_column(Integer, default=0)
    modified_calls: Mapped[int] = mapped_column(Integer, default=0)
    duplicates_removed: Mapped[int] = mapped_column(Integer, default=0)
    documents_processed: Mapped[int] = mapped_column(Integer, default=0)
    ocr_failures: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JSON, default=list)


class ChangeHistory(Base):
    __tablename__ = "change_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("funding_opportunities.id", ondelete="CASCADE"), index=True)
    change_type: Mapped[str] = mapped_column(String(40))
    field: Mapped[str | None] = mapped_column(String(80))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str] = mapped_column(String(300))
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserPreference(Base):
    __tablename__ = "user_preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(80), unique=True)
    language: Mapped[str] = mapped_column(String(10), default="en")
    theme: Mapped[str] = mapped_column(String(10), default="light")
    email: Mapped[str | None] = mapped_column(String(255))
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64))
    channels: Mapped[list] = mapped_column(JSON, default=lambda: ["in_app"])
    alert_kinds: Mapped[list] = mapped_column(JSON, default=lambda: [
        "new_match", "deadline_extended", "eligibility_changed", "newly_opened", "closing_soon"])
    consent_notifications: Mapped[bool] = mapped_column(Boolean, default=False)
    unsubscribe_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    unsubscribed: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(120))
    target: Mapped[str | None] = mapped_column(String(255))
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
