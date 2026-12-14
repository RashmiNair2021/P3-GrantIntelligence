"""Notification creation, preferences, consent, de-duplication and delivery."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from config.settings import get_settings
from database.database_manager import session_scope
from database.models import (ApplicationTracker, ChangeHistory, FundingOpportunity, Notification,
                             SavedOpportunity, UserPreference)
from notifications.email_service import send_email, send_telegram

KIND_MAP = {"deadline_extended": "deadline_extended", "eligibility_updated": "eligibility_changed",
            "newly_opened": "newly_opened", "new_announcement": "new_match", "withdrawn": "eligibility_changed",
            "corrigendum": "deadline_extended", "funding_changed": "eligibility_changed"}


def get_prefs(owner_key: str) -> UserPreference:
    with session_scope() as db:
        p = db.scalar(select(UserPreference).where(UserPreference.owner_key == owner_key))
        if not p:
            p = UserPreference(owner_key=owner_key, unsubscribe_token=secrets.token_urlsafe(24))
            db.add(p)
            db.flush()
        return p


def update_prefs(owner_key: str, **fields) -> None:
    get_prefs(owner_key)
    with session_scope() as db:
        p = db.scalar(select(UserPreference).where(UserPreference.owner_key == owner_key))
        for k, v in fields.items():
            setattr(p, k, v)
        if fields.get("consent_notifications"):
            p.unsubscribed = False


def unsubscribe(token: str) -> bool:
    with session_scope() as db:
        p = db.scalar(select(UserPreference).where(UserPreference.unsubscribe_token == token))
        if not p:
            return False
        p.unsubscribed, p.channels = True, ["in_app"]
        return True


def notify(owner_key: str, kind: str, title: str, body: str, dedup_key: str,
           opportunity_id: int | None = None) -> bool:
    """Create an in-app notification and deliver via opted-in channels. Duplicate-safe."""
    prefs = get_prefs(owner_key)
    if kind not in (prefs.alert_kinds or []) and kind != "closing_soon":
        return False
    sent = ["in_app"]
    try:
        with session_scope() as db:
            db.add(Notification(owner_key=owner_key, kind=kind, title=title, body=body, dedup_key=dedup_key,
                                opportunity_id=opportunity_id, channels_sent=sent))
    except IntegrityError:
        return False  # already notified
    if prefs.consent_notifications and not prefs.unsubscribed:
        unsub = f"{get_settings().api_base_url}/notifications/unsubscribe/{prefs.unsubscribe_token}"
        if "email" in prefs.channels and send_email(prefs.email, f"P3: {title}", body, unsub):
            sent.append("email")
        if "telegram" in prefs.channels and send_telegram(prefs.telegram_chat_id, f"{title}\n{body}"):
            sent.append("telegram")
        with session_scope() as db:
            n = db.scalar(select(Notification).where(Notification.owner_key == owner_key,
                                                     Notification.dedup_key == dedup_key))
            n.channels_sent = sent
    return True


def list_notifications(owner_key: str, unread_only: bool = False) -> list[Notification]:
    with session_scope() as db:
        q = select(Notification).where(Notification.owner_key == owner_key).order_by(Notification.created_at.desc())
        if unread_only:
            q = q.where(Notification.read.is_(False))
        return list(db.scalars(q.limit(100)))


def mark_read(owner_key: str) -> None:
    with session_scope() as db:
        db.query(Notification).filter(Notification.owner_key == owner_key).update({"read": True})


def _owners_for(db, opp_id: int) -> set[str]:
    owners = {r.owner_key for r in db.scalars(select(SavedOpportunity).where(SavedOpportunity.opportunity_id == opp_id))}
    owners |= {r.owner_key for r in db.scalars(select(ApplicationTracker).where(ApplicationTracker.opportunity_id == opp_id))}
    return owners


def dispatch_change_alerts(since_hours: int = 24) -> int:
    """Turn recent change_history rows into alerts for users who saved/track the opportunity."""
    since = datetime.now(timezone.utc) - timedelta(hours=since_hours)
    count = 0
    with session_scope() as db:
        rows = [(c.id, c.opportunity_id, c.change_type, c.message) for c in db.scalars(
            select(ChangeHistory).where(ChangeHistory.detected_at >= since))]
        targets = {oid: _owners_for(db, oid) for _, oid, _, _ in rows}
        names = {o.id: o.scheme_name for o in db.scalars(select(FundingOpportunity).where(
            FundingOpportunity.id.in_(list(targets) or [-1])))}
    for cid, oid, ctype, msg in rows:
        kind = KIND_MAP.get(ctype)
        if not kind:
            continue
        for owner in targets.get(oid, ()):
            count += notify(owner, kind, msg, f"{names.get(oid, 'Funding opportunity')}: {msg}",
                            dedup_key=f"change:{cid}", opportunity_id=oid)
    return count
