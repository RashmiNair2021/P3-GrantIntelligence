"""Engine/session management and repository helpers."""
from __future__ import annotations

import hashlib
import logging
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Iterator

import bcrypt
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from config.settings import get_settings
from database.models import (AuditLog, Base, ChangeHistory, FundingAgency, FundingDocument,
                             FundingOpportunity, ScraperLog, User)
from database.schemas import FundingSchema

log = logging.getLogger(__name__)
_engine = None
_SessionLocal = None


def get_engine(url: str | None = None):
    global _engine, _SessionLocal
    if _engine is None or url:
        url = url or get_settings().database_url
        kwargs = {"pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        _engine = create_engine(url, **kwargs)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def init_db(url: str | None = None) -> None:
    engine = get_engine(url)
    Base.metadata.create_all(engine)
    _ensure_admin()


@contextmanager
def session_scope() -> Iterator[Session]:
    get_engine()
    s = _SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


# ---------------------------------------------------------------- users
def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def _ensure_admin() -> None:
    s = get_settings()
    if not s.admin_password:
        return  # no default admin password is ever created
    with session_scope() as db:
        if not db.scalar(select(User).where(User.email == s.admin_email)):
            db.add(User(email=s.admin_email, password_hash=hash_password(s.admin_password),
                        role="admin", full_name="Administrator", consent_store_data=True))


def create_user(email: str, password: str, full_name: str = "", consent: bool = False) -> User:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    with session_scope() as db:
        if db.scalar(select(User).where(User.email == email.lower())):
            raise ValueError("An account with this email already exists.")
        u = User(email=email.lower(), password_hash=hash_password(password), full_name=full_name,
                 consent_store_data=consent)
        db.add(u)
        db.flush()
        return u


def authenticate(email: str, password: str) -> User | None:
    with session_scope() as db:
        u = db.scalar(select(User).where(User.email == email.lower()))
        return u if u and verify_password(password, u.password_hash) else None


def delete_user_data(user_id: int) -> None:
    """User-controlled deletion: removes account, profiles and all owned records."""
    from database.models import ApplicationTracker, Notification, SavedOpportunity, UserPreference
    key = f"user:{user_id}"
    with session_scope() as db:
        for model in (SavedOpportunity, ApplicationTracker, Notification, UserPreference):
            db.query(model).filter(model.owner_key == key).delete()
        u = db.get(User, user_id)
        if u:
            db.delete(u)
        db.add(AuditLog(actor=key, action="delete_account", target=key))


def audit(actor: str, action: str, target: str | None = None, details: dict | None = None) -> None:
    with session_scope() as db:
        db.add(AuditLog(actor=actor, action=action, target=target, details=details))


# ---------------------------------------------------------- opportunities
def fingerprint(scheme: FundingSchema, call_year: int | None) -> str:
    """Stable dedup key. Includes call year so annual editions are never merged."""
    from processing.deduplication import normalise_title
    basis = "|".join([scheme.funding_agency.lower().strip(), normalise_title(scheme.scheme_name),
                      str(call_year or "")])
    return hashlib.sha256(basis.encode()).hexdigest()


def get_or_create_agency(db: Session, code: str, name: str, ministry: str | None = None,
                         home_url: str | None = None) -> FundingAgency:
    a = db.scalar(select(FundingAgency).where(FundingAgency.code == code))
    if not a:
        a = FundingAgency(code=code, name=name, ministry=ministry, home_url=home_url)
        db.add(a)
        db.flush()
    return a


def _json_ready(scheme: FundingSchema) -> dict:
    return scheme.model_dump(mode="json")


def save_opportunity(db: Session, scheme: FundingSchema, agency: FundingAgency | None,
                     call_year: int | None, is_demo: bool = False) -> tuple[FundingOpportunity, str]:
    """Insert or update. Returns (row, 'new'|'modified'|'unchanged')."""
    from processing.change_detection import diff_schemes, record_changes
    fp = fingerprint(scheme, call_year)
    row = db.scalar(select(FundingOpportunity).where(FundingOpportunity.fingerprint == fp))
    now = datetime.now(timezone.utc)
    payload = _json_ready(scheme)
    if row is None:
        row = FundingOpportunity(
            scheme_id=scheme.scheme_id or fp[:16], fingerprint=fp, agency=agency,
            scheme_name=scheme.scheme_name, funding_agency=scheme.funding_agency,
            ministry=scheme.ministry, call_year=call_year, data=payload,
            application_status=scheme.application_status, opening_date=scheme.opening_date,
            closing_date=scheme.closing_date, is_rolling=scheme.is_rolling, is_demo=is_demo,
            extraction_confidence=scheme.extraction_confidence, source_url=scheme.source_url,
            last_verified=now, review_status="approved" if is_demo else "pending")
        db.add(row)
        db.flush()
        db.add(ChangeHistory(opportunity_id=row.id, change_type="new_announcement",
                             message="New funding opportunity discovered."))
        return row, "new"
    changes = diff_schemes(FundingSchema(**row.data), scheme)
    row.last_verified = now
    if not changes:
        row.data = {**row.data, **{k: payload[k] for k in ("last_verified", "closes_at", "date_conflict")}}
        return row, "unchanged"
    record_changes(db, row.id, changes)
    row.data = payload
    row.scheme_name = scheme.scheme_name
    row.application_status = scheme.application_status
    row.opening_date, row.closing_date = scheme.opening_date, scheme.closing_date
    row.is_rolling = scheme.is_rolling
    row.extraction_confidence = scheme.extraction_confidence
    return row, "modified"


def list_opportunities(include_demo: bool | None = None, approved_only: bool = False) -> list[FundingOpportunity]:
    if include_demo is None:
        include_demo = get_settings().demo_mode
    with session_scope() as db:
        q = select(FundingOpportunity)
        if not include_demo:
            q = q.where(FundingOpportunity.is_demo.is_(False))
        if approved_only:
            q = q.where(FundingOpportunity.review_status != "rejected")
        return list(db.scalars(q))


def get_opportunity(opp_id: int) -> FundingOpportunity | None:
    with session_scope() as db:
        o = db.get(FundingOpportunity, opp_id)
        if o:
            _ = o.documents  # eager-load for detached use
        return o


def homepage_stats() -> dict:
    """Live statistics computed from the database – never fabricated."""
    from processing.deadline_validator import classify_status
    opps = list_opportunities(approved_only=True)
    active = [o for o in opps if classify_status(FundingSchema(**o.data)) in ("active", "rolling")]
    domains = {d for o in opps for d in (o.data.get("research_domains") or [])}
    agencies = {o.funding_agency for o in opps}
    with session_scope() as db:
        last = db.scalar(select(func.max(ScraperLog.finished_at)).where(
            ScraperLog.status.in_(["success", "partial"])))
    return {"verified_active_calls": len(active), "funding_agencies": len(agencies),
            "research_domains": len(domains), "last_data_update": last,
            "total": len(opps), "demo": get_settings().demo_mode}


def admin_stats() -> dict:
    from processing.deadline_validator import classify_status
    with session_scope() as db:
        opps = list(db.scalars(select(FundingOpportunity).where(FundingOpportunity.is_demo.is_(False))))
        statuses = [classify_status(FundingSchema(**o.data)) for o in opps]
        week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        logs = list(db.scalars(select(ScraperLog).where(ScraperLog.source_code != "DEMO")
                              .order_by(ScraperLog.started_at.desc()).limit(200)))
        recent = [l for l in logs if l.started_at and l.started_at.replace(tzinfo=timezone.utc) >= week_ago]
        confs = [o.extraction_confidence for o in opps if o.extraction_confidence is not None]
        return {
            "total_schemes": len(opps),
            "active_calls": sum(s in ("active", "rolling") for s in statuses),
            "expired_calls": sum(s == "closed" for s in statuses),
            "new_calls_7d": sum(l.new_calls for l in recent),
            "modified_calls_7d": sum(l.modified_calls for l in recent),
            "duplicates_removed": sum(l.duplicates_removed for l in logs),
            "documents_processed": db.scalar(select(func.count(FundingDocument.id)).join(FundingOpportunity).where(
                FundingOpportunity.is_demo.is_(False))) or 0,
            "ocr_failures": db.scalar(select(func.count(FundingDocument.id)).join(FundingOpportunity).where(
                FundingOpportunity.is_demo.is_(False), FundingDocument.ocr_failed)) or 0,
            "avg_confidence": round(sum(confs) / len(confs), 2) if confs else None,
            "manual_review": sum(o.review_status == "pending" for o in opps),
            "last_success": max((l.finished_at for l in logs if l.status in ("success", "partial") and l.finished_at), default=None),
        }


def today_ist() -> date:
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()
