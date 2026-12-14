"""PDF reports (ReportLab). Every report carries generation date, startup summary,
opportunity details, eligibility findings, official sources and verification dates."""
from __future__ import annotations

import io
from datetime import datetime
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

from database.schemas import Recommendation, StartupProfileSchema

NAVY, TEAL = colors.HexColor("#0b1f44"), colors.HexColor("#0f766e")
STATUS_COLORS = {"GREEN": "#15803d", "YELLOW": "#a16207", "ORANGE": "#c2410c", "RED": "#b91c1c", "GREY": "#475569"}
ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Title"], textColor=NAVY, fontSize=20)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=NAVY)
H3 = ParagraphStyle("h3", parent=ss["Heading3"], textColor=TEAL)
BODY = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
SMALL = ParagraphStyle("s", parent=BODY, fontSize=8, textColor=colors.HexColor("#475569"))


def _esc(t) -> str:
    return (str(t) if t is not None else "Not specified").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("₹", "Rs. ")


def _money(v) -> str:
    return f"Rs. {v:,.0f}" if v else "Not specified"


def _header(title: str, profile: StartupProfileSchema, demo: bool) -> list:
    now = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %H:%M IST")
    els = [Paragraph("P3 – AI-Powered Funding Discovery", SMALL), Paragraph(_esc(title), H1),
           Paragraph(f"Generated: {now}", SMALL)]
    if demo:
        els.append(Paragraph("<font color='#b91c1c'><b>Contains DEMONSTRATION data – not real funding calls.</b></font>", BODY))
    els += [Spacer(1, 4 * mm), Paragraph("Startup summary", H2)]
    rows = [["Idea", profile.startup_idea], ["Domains", ", ".join(profile.domains[:6])], ["Stage", profile.stage],
            ["Funding required", _money(profile.funding_required_inr)], ["Purpose", ", ".join(profile.funding_purpose)],
            ["Location", profile.location], ["Registered", profile.incorporation_status],
            ["DPIIT recognition", profile.dpiit_recognition]]
    els.append(_table([[Paragraph(f"<b>{a}</b>", BODY), Paragraph(_esc(b if b not in ("", []) else None), BODY)]
                       for a, b in rows], [40 * mm, 130 * mm]))
    els.append(Paragraph("The relevance score indicates fit with your profile. It is not the probability of "
                         "receiving funding. Always confirm details in the official guidelines.", SMALL))
    return els


def _table(rows, widths, header=False) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("FONTSIZE", (0, 0), (-1, -1), 8.5)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(style))
    return t


def _sources(r: Recommendation) -> list:
    out = [Paragraph("Official sources", H3)]
    seen = set()
    for ref in [*r.scheme.source_references][:6]:
        key = (ref.url, ref.page)
        if key in seen:
            continue
        seen.add(key)
        out.append(Paragraph(f"• {_esc(ref.document_title or 'Source')}{', page ' + str(ref.page) if ref.page else ''}: "
                             f"<link href='{_esc(ref.url)}' color='blue'>{_esc(ref.url)}</link>", SMALL))
    if not seen and r.scheme.source_url:
        out.append(Paragraph(f"• {_esc(r.scheme.source_url)}", SMALL))
    out.append(Paragraph(f"Last verified: {_esc(r.scheme.last_verified or 'Not recorded')}", SMALL))
    return out


def _eligibility_table(r: Recommendation) -> Table:
    rows = [["Requirement", "Official", "Your profile", "Result", "Action / source"]]
    for c in r.eligibility.checks:
        src = f"p.{c.source.page}" if c.source and c.source.page else ("source" if c.source else "")
        rows.append([Paragraph(_esc(c.criterion), BODY), Paragraph(_esc(c.official_requirement), BODY),
                     Paragraph(_esc(c.user_status), BODY), Paragraph(_esc(c.result.upper()), BODY),
                     Paragraph(_esc((c.corrective_action or c.missing_information or "") + (f" [{src}]" if src else "")), BODY)])
    return _table(rows, [30 * mm, 42 * mm, 30 * mm, 20 * mm, 48 * mm], header=True)


def _opportunity_block(r: Recommendation, full: bool = True) -> list:
    s = r.scheme
    col = STATUS_COLORS[r.eligibility.status]
    els = [Paragraph(_esc(s.scheme_name), H2),
           Paragraph(f"{_esc(s.funding_agency)} · Max: {_money(s.maximum_funding_inr)} · Deadline: "
                     f"{s.closing_date.strftime('%d %b %Y') if s.closing_date else ('Rolling' if s.is_rolling else 'Not verified')}"
                     f"{' (' + str(r.days_remaining) + ' days left)' if r.days_remaining is not None and r.days_remaining >= 0 else ''}", BODY),
           Paragraph(f"<font color='{col}'><b>{r.eligibility.status} – {_esc(r.eligibility.label)}</b></font> · "
                     f"Relevance {r.relevance_score:.0f}/100 · Readiness {r.readiness_score:.0f}% · "
                     f"Information confidence {r.information_confidence:.0f}%", BODY),
           Paragraph(_esc(s.scheme_description[:600]), BODY), Paragraph("Why this matches", H3)]
    els += [Paragraph("• " + _esc(w), BODY) for w in r.why_matches]
    if r.missing_requirements:
        els.append(Paragraph("Missing requirements", H3))
        els += [Paragraph("• " + _esc(m), BODY) for m in r.missing_requirements]
    if full:
        els += [Paragraph("Eligibility findings", H3), _eligibility_table(r)]
    els += _sources(r) + [Spacer(1, 6 * mm)]
    return els


def _build(elements: list, landscape_mode: bool = False) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4) if landscape_mode else A4, leftMargin=16 * mm,
                            rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm, title="P3 report")
    doc.build(elements)
    return buf.getvalue()


def recommendation_report(profile: StartupProfileSchema, recs: list[Recommendation], demo: bool = False) -> bytes:
    els = _header("Personalised Funding Recommendation Report", profile, demo)
    if not recs:
        els.append(Paragraph("No verified active funding opportunities currently match your idea.", BODY))
    for r in recs:
        els += _opportunity_block(r, full=False)
    return _build(els)


def eligibility_report(profile: StartupProfileSchema, rec: Recommendation, action_plan: list[str],
                       demo: bool = False) -> bytes:
    els = _header(f"Eligibility Analysis – {rec.scheme.scheme_name}", profile, demo)
    els += _opportunity_block(rec, full=True)
    els += [Paragraph("Personalised action plan", H2)] + [Paragraph(f"{i}. {_esc(s)}", BODY)
                                                         for i, s in enumerate(action_plan, 1)]
    return _build(els)


def readiness_checklist(profile: StartupProfileSchema, rec: Recommendation, checklist: list[dict],
                        demo: bool = False) -> bytes:
    els = _header(f"Application Readiness Checklist – {rec.scheme.scheme_name}", profile, demo)
    rows = [["", "Item", "Why it matters"]] + [
        ["☑" if c["done"] else "☐", Paragraph(_esc(c["item"]), BODY), Paragraph(_esc(c["why"]), BODY)] for c in checklist]
    els += [Paragraph(f"Readiness: {rec.readiness_score:.0f}%", H2), _table(rows, [10 * mm, 80 * mm, 80 * mm], header=True)]
    els += _opportunity_block(rec, full=True)
    return _build(els)


def comparison_report(profile: StartupProfileSchema, recs: list[Recommendation], best_reason: str,
                      demo: bool = False) -> bytes:
    els = _header("Funding Comparison Report", profile, demo)
    attrs = [("Agency", lambda r: r.scheme.funding_agency), ("Max funding", lambda r: _money(r.scheme.maximum_funding_inr)),
             ("Eligibility", lambda r: r.eligibility.status), ("Stage", lambda r: ", ".join(r.scheme.startup_stage) or None),
             ("Deadline", lambda r: r.scheme.closing_date.strftime("%d %b %Y") if r.scheme.closing_date else ("Rolling" if r.scheme.is_rolling else None)),
             ("Documents", lambda r: ", ".join(r.scheme.required_documents[:5]) or None),
             ("Duration", lambda r: r.scheme.funding_duration),
             ("Collaboration", lambda r: "Academic route" if r.eligibility.direct_startup_funding is False else
              ("Academic partner" if r.scheme.academic_partner_required else ("Incubator" if r.scheme.incubator_required else "None stated"))),
             ("Readiness", lambda r: f"{r.readiness_score:.0f}%"), ("Relevance", lambda r: f"{r.relevance_score:.0f}/100"),
             ("Last verified", lambda r: r.scheme.last_verified[:10] if r.scheme.last_verified else None)]
    w = (250 * mm) / (len(recs) + 1)
    rows = [[""] + [Paragraph(f"<b>{_esc(r.scheme.scheme_name[:70])}</b>", SMALL) for r in recs]]
    rows += [[Paragraph(f"<b>{a}</b>", SMALL)] + [Paragraph(_esc(f(r)), SMALL) for r in recs] for a, f in attrs]
    els += [PageBreak(), Paragraph("Side-by-side comparison", H2), _table(rows, [w] * (len(recs) + 1), header=False),
            Paragraph("Recommended priority", H2), Paragraph(_esc(best_reason), BODY)]
    for r in recs:
        els += _sources(r)
    return _build(els, landscape_mode=True)
