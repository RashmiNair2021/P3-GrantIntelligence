"""API, auth, notifications and export tests."""
from datetime import date

import fitz
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import io

from api.main import app
from database.database_manager import list_opportunities
from database.models import SavedOpportunity
from database.schemas import FundingSchema
from exports.calendar_generator import deadlines_ics
from exports.excel_generator import database_csv, matches_xlsx
from exports.pdf_generator import comparison_report, eligibility_report, recommendation_report
from intelligence.idea_analyser import analyse_idea
from intelligence.readiness_engine import action_plan
from intelligence.recommender import recommend

IDEA = ("I am developing an AI-based solution for detecting diseases in poultry farms using computer vision. "
        "We have a working prototype and need 20 lakh rupees for product development and field validation.")


def test_api_flow(seeded):
    with TestClient(app) as c:
        assert c.get("/health").json()["status"] == "ok"
        assert c.get("/grants/stats").json()["total"] >= 7
        a = c.post("/analyse", json={"text": IDEA}).json()
        assert a["language"] == "en" and a["follow_up_questions"]
        r = c.post("/recommend", json={"profile": a["profile"], "english_text": a["english_text"]}).json()
        assert "sections" in r
        oid = c.get("/grants").json()[0]["id"]
        e = c.post(f"/eligibility/{oid}", json=a["profile"]).json()
        assert e["eligibility"]["status"] in {"GREEN", "YELLOW", "ORANGE", "RED", "GREY"}
        q = c.post("/assistant", json={"question": "Do I need DPIIT recognition?", "profile": a["profile"]}).json()
        assert q["answer"]
        assert c.get("/voice/status").json()["browser_fallback"] is True


def test_auth_and_admin_rbac(seeded):
    with TestClient(app) as c:
        assert c.get("/admin/stats").status_code == 401
        assert c.post("/auth/register", json={"email": "f@x.in", "password": "longpassword", "consent": False}).status_code == 400
        tok = c.post("/auth/register", json={"email": "f@x.in", "password": "longpassword", "consent": True}).json()["token"]
        assert c.get("/admin/stats", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        adm = c.post("/auth/login", json={"email": "admin@example.com", "password": "AdminPass123"}).json()["token"]
        assert c.get("/admin/stats", headers={"Authorization": f"Bearer {adm}"}).status_code == 200
        assert c.delete("/me", headers={"Authorization": f"Bearer {tok}"}).json()["deleted"]


def test_input_validation(seeded):
    with TestClient(app) as c:
        assert c.post("/analyse", json={"text": "hi"}).status_code == 422
        bad = c.post("/voice/transcribe", files={"audio": ("x.exe", b"MZ", "application/octet-stream")})
        assert bad.status_code in (400, 503)


def _recs(today):
    p = analyse_idea(IDEA)
    secs = recommend(p, IDEA, today=today)
    return p, secs["active"] + secs["upcoming"]


def test_exports(seeded, today):
    p, recs = _recs(today)
    for pdf in (recommendation_report(p, recs, True), eligibility_report(p, recs[0], action_plan(p, recs[0].eligibility, recs[0].scheme), True),
                comparison_report(p, recs[:3], "Because.", True)):
        doc = fitz.open(stream=pdf, filetype="pdf")
        text = "".join(pg.get_text() for pg in doc)
        assert "Generated:" in text and "Startup summary" in text and "Official sources" in text
        assert "Last verified" in text and "DEMONSTRATION" in text
    wb = load_workbook(io.BytesIO(matches_xlsx(p, recs, True)))
    assert wb.sheetnames == ["Matching Opportunities", "Eligibility Findings"]
    csv = database_csv([(o.id, FundingSchema(**o.data), o.is_demo) for o in list_opportunities(include_demo=True)])
    assert b"scheme_name" in csv
    ics = deadlines_ics([r.scheme for r in recs])
    assert b"BEGIN:VEVENT" in ics and b"VALARM" in ics


def test_reminders_and_dedup_notifications(seeded):
    from database.database_manager import session_scope
    from notifications.reminder_service import send_due_reminders
    from notifications.notification_manager import list_notifications
    opp = next(o for o in list_opportunities(include_demo=True) if "Women Health" in o.scheme_name)
    close = date.fromisoformat(opp.data["closing_date"])
    with session_scope() as db:
        db.add(SavedOpportunity(owner_key="guest:t1", opportunity_id=opp.id))
    day = date.fromordinal(close.toordinal() - 3)
    assert send_due_reminders(day) == 1
    assert send_due_reminders(day) == 0  # duplicate prevented
    assert list_notifications("guest:t1")[0].kind == "closing_soon"
