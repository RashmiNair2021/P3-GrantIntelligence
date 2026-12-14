"""Deadline reminders at 30/15/7/3/1 days for saved and tracked opportunities."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select

from database.database_manager import session_scope, today_ist
from database.models import ApplicationTracker, FundingOpportunity, SavedOpportunity
from database.schemas import FundingSchema
from notifications.notification_manager import notify
from processing.deadline_validator import classify_status

REMINDER_DAYS = (30, 15, 7, 3, 1)


def due_reminders(today: date | None = None) -> list[tuple[str, int, str, int]]:
    today = today or today_ist()
    out = []
    with session_scope() as db:
        pairs = {(r.owner_key, r.opportunity_id, tuple(REMINDER_DAYS)) for r in db.scalars(select(SavedOpportunity))}
        pairs |= {(r.owner_key, r.opportunity_id, tuple(r.reminder_days or REMINDER_DAYS))
                  for r in db.scalars(select(ApplicationTracker)) if r.stage not in ("Submitted", "Under Review",
                                                                                      "Approved", "Rejected")}
        for owner, oid, days in pairs:
            o = db.get(FundingOpportunity, oid)
            if not o:
                continue
            s = FundingSchema(**o.data)
            if classify_status(s, today) != "active" or not s.closing_date:
                continue
            left = (s.closing_date - today).days
            if left in days:
                out.append((owner, oid, s.scheme_name, left))
    return out


def send_due_reminders(today: date | None = None) -> int:
    n = 0
    for owner, oid, name, left in due_reminders(today):
        n += notify(owner, "closing_soon", f"Application closes in {left} day{'s' if left > 1 else ''}",
                    f"{name} closes in {left} day(s). Check your document checklist in P3.",
                    dedup_key=f"reminder:{oid}:{left}", opportunity_id=oid)
    return n
