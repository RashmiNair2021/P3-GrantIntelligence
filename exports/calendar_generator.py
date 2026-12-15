"""ICS calendar of application deadlines (IST), with 7-day and 1-day alarms."""
from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from icalendar import Alarm, Calendar, Event

from database.schemas import FundingSchema

IST = ZoneInfo("Asia/Kolkata")


def deadlines_ics(schemes: list[FundingSchema]) -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//P3 Grant Intelligence//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", "P3 Funding Deadlines")
    for s in schemes:
        if not s.closing_date:
            continue
        ev = Event()
        ev.add("uid", f"{s.scheme_id or abs(hash(s.scheme_name))}-{s.closing_date}@p3")
        ev.add("summary", f"Deadline: {s.scheme_name[:120]}")
        start = datetime.fromisoformat(s.closes_at) if s.closes_at else s.closing_date
        ev.add("dtstart", start)
        ev.add("dtend", start + (timedelta(hours=1) if s.closes_at else timedelta(days=1)))
        ev.add("dtstamp", datetime.now(IST))
        ev.add("description", f"{s.funding_agency}\nApply: {s.application_url or s.source_url}\n"
                              f"Official source: {s.official_pdf_url or s.source_url}\n"
                              f"Last verified: {s.last_verified}\n"
                              "Time shown is indicative; check the official portal for the exact closing time.")
        ev.add("url", s.application_url or s.source_url)
        for days in (30, 15, 7, 3, 1):
            a = Alarm()
            a.add("action", "DISPLAY")
            a.add("description", f"{s.scheme_name[:80]} closes in {days} day(s)")
            a.add("trigger", timedelta(days=-days))
            ev.add_component(a)
        cal.add_component(ev)
    return cal.to_ical()
