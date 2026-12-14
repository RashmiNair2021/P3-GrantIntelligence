"""Persistent background scheduler (APScheduler, IST).

Default: scrape at 06:00 and 18:00 IST, reminders daily at 08:00 IST.
Run standalone as a dedicated worker:  python -m scheduler.scheduler
The admin dashboard can change the schedule (stored in data/schedule.json).
"""
from __future__ import annotations

import json
import logging
import time

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from config.settings import BASE_DIR, get_settings

log = logging.getLogger(__name__)
SCHEDULE_FILE = BASE_DIR / "data" / "schedule.json"
_sched: BackgroundScheduler | None = None


def load_schedule() -> dict:
    s = get_settings()
    if SCHEDULE_FILE.exists():
        return json.loads(SCHEDULE_FILE.read_text())
    return {"scrape_hours": s.scrape_cron_hours, "scrape_minute": s.scrape_cron_minute, "reminder_hour": 8}


def save_schedule(scrape_hours: str, scrape_minute: int = 0, reminder_hour: int = 8) -> None:
    CronTrigger(hour=scrape_hours, minute=scrape_minute)  # validates
    SCHEDULE_FILE.write_text(json.dumps({"scrape_hours": scrape_hours, "scrape_minute": scrape_minute,
                                         "reminder_hour": reminder_hour}))
    if _sched:
        _configure(_sched)


def _scrape_job():
    from scrapers.scraper_manager import run_all
    log.info("Scheduled scrape: %s", run_all())


def _reminder_job():
    from notifications.reminder_service import send_due_reminders
    log.info("Reminders sent: %s", send_due_reminders())


def _configure(sched: BackgroundScheduler) -> None:
    cfg = load_schedule()
    tz = get_settings().timezone
    sched.add_job(_scrape_job, CronTrigger(hour=cfg["scrape_hours"], minute=cfg["scrape_minute"], timezone=tz),
                  id="scrape", replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600)
    sched.add_job(_reminder_job, CronTrigger(hour=cfg["reminder_hour"], minute=0, timezone=tz),
                  id="reminders", replace_existing=True, max_instances=1, coalesce=True)


def start_scheduler() -> BackgroundScheduler:
    global _sched
    if _sched is None:
        _sched = BackgroundScheduler(timezone=get_settings().timezone)
        _configure(_sched)
        _sched.start()
    return _sched


def next_runs() -> dict:
    if not _sched:
        return {}
    return {j.id: str(j.next_run_time) for j in _sched.get_jobs()}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from database.database_manager import init_db
    init_db()
    start_scheduler()
    log.info("Scheduler running: %s", next_runs())
    while True:
        time.sleep(3600)
