"""Integration tests: extraction → storage → matching for the 8 required startup ideas."""
import pytest

from database.database_manager import list_opportunities
from database.schemas import FundingSchema
from intelligence.idea_analyser import analyse_idea, parse_funding
from intelligence.recommender import recommend
from processing.deadline_validator import classify_status
from voice.language_detection import detect_language
from voice.translation import to_english

IDEAS = {
    "poultry": ("I am developing an AI-based solution for detecting diseases in poultry farms using computer vision. "
                "We have a working prototype and need 20 lakh rupees for product development and field validation.",
                "AgriTech and Animal Health"),
    "waste": ("Automated solid waste segregation machine using computer vision for municipal corporations. Prototype ready.",
              None),  # demo waste call is closed -> must not be in active
    "sanitary": ("Smart sanitary pad dispensing machine with UPI integration for schools and offices. Working prototype.",
                 "Women Health and Hygiene"),
    "drone": ("Drone-based agricultural monitoring for crop health using remote sensing and deep learning.",
              "AgriTech and Animal Health"),
    "crowd": ("AI-based crowd counting and public safety system using CCTV video analytics.", None),
    "biotech": ("Biotechnology-based healthcare innovation: a low-cost diagnostics kit using biosensors. Proof of concept done.",
                "Biotech Ignition"),
    "energy": ("Renewable energy and battery management system for electric vehicles. We have an MVP. Based in Pune, "
               "registered private limited company.", "Clean Energy and Battery"),
    "robotics": ("Robotics and industrial automation for small manufacturers using cobots.", "Robotics and Industry 4.0"),
}


def _all(secs):
    return [r for v in secs.values() for r in v]


@pytest.mark.parametrize("key", list(IDEAS))
def test_eight_ideas(seeded, today, key):
    text, expected = IDEAS[key]
    p = analyse_idea(text)
    secs = recommend(p, text, today=today)
    for r in secs["active"]:
        assert classify_status(r.scheme, today) in ("active", "rolling")
    if expected:
        names = [r.scheme.scheme_name for r in _all(secs)[:3]]
        assert any(expected in n for n in names), names


def test_poultry_ranked_first_and_semantic(seeded, today):
    p = analyse_idea(IDEAS["poultry"][0])
    assert {"Animal Healthcare", "Agritech", "Precision Agriculture"} <= set(p.domains)
    top = recommend(p, IDEAS["poultry"][0], today=today)["active"][0]
    assert "AgriTech and Animal Health" in top.scheme.scheme_name
    assert top.scheme.closing_date.isoformat() > "2027-02-01"  # corrigendum extension applied


def test_expired_grants_excluded_from_active(seeded, today):
    secs = recommend(analyse_idea(IDEAS["waste"][0]), IDEAS["waste"][0], today=today)
    assert not any("Smart Cities Waste" in r.scheme.scheme_name for r in secs["active"])
    assert any("Smart Cities Waste" in r.scheme.scheme_name for r in secs["recently_closed"])


def test_research_only_grant_categorised(seeded, today):
    secs = recommend(analyse_idea(IDEAS["poultry"][0]), IDEAS["poultry"][0], today=today)
    core = [r for r in _all(secs) if "Core Research Grant" in r.scheme.scheme_name]
    assert core and core[0].eligibility.direct_startup_funding is False and core[0].eligibility.status != "GREEN"


def test_upcoming_section(seeded, today):
    secs = recommend(analyse_idea(IDEAS["robotics"][0]), IDEAS["robotics"][0], today=today)
    assert any("Robotics" in r.scheme.scheme_name for r in secs["upcoming"])


def test_extraction_has_page_references(seeded):
    for o in list_opportunities(include_demo=True):
        s = FundingSchema(**o.data)
        assert s.source_references and any(r.page for r in s.source_references)
        assert s.maximum_funding_inr is not None


def test_missing_info_not_invented(seeded):
    for o in list_opportunities(include_demo=True):
        s = FundingSchema(**o.data)
        if "Core Research Grant" in s.scheme_name:
            assert s.dpiit_recognition_required is None and s.maximum_startup_age_years is None


def test_profile_extraction_fields():
    p = analyse_idea(IDEAS["poultry"][0])
    assert p.stage == "Working Prototype" and p.funding_required_inr == 2_000_000
    assert set(p.funding_purpose) >= {"Product Development", "Field Validation"}
    assert p.dpiit_recognition is None and p.incorporation_status is None
    assert parse_funding("need 1.2 crore") == 12_000_000


@pytest.mark.parametrize("lang,text,domain", [
    ("en", "We are building drones for crop monitoring with a working prototype.", "Drones"),
    ("hi", "हम कंप्यूटर विज़न से ठोस कचरे को अलग करने वाली मशीन बना रहे हैं। प्रोटोटाइप है और 30 लाख रुपये चाहिए।", "Waste Management"),
    ("mr", "आम्ही कृत्रिम बुद्धिमत्तेवर आधारित कोंबड्यांच्या आजार ओळखणारी प्रणाली विकसित करत आहोत. प्रोटोटाइप तयार आहे.", "Animal Healthcare"),
    ("ml", "ഞങ്ങൾ കോഴി രോഗം കണ്ടെത്താൻ ക്യാമറ ഉപയോഗിക്കുന്ന എഐ സംവിധാനം വികസിപ്പിക്കുന്നു.", "Animal Healthcare"),
    ("ta", "நாங்கள் விவசாயம் கண்காணிப்புக்கான ட்ரோன் அமைப்பை உருவாக்குகிறோம். முன்மாதிரி தயாராக உள்ளது.", "Drones"),
])
def test_multilingual_queries(lang, text, domain):
    det, conf, _ = detect_language(text)
    assert det == lang
    en, _ = to_english(text, det)
    p = analyse_idea(en, det)
    assert domain in p.domains


def test_code_mixed_detection():
    lang, _, mixed = detect_language("हम एक AI based poultry monitoring app बना रहे हैं")
    assert lang == "hi" and mixed


def test_weaker_matches_are_separate_and_labelled(seeded, today):
    secs = recommend(analyse_idea(IDEAS["waste"][0]), IDEAS["waste"][0], today=today)
    assert secs["active"] == []  # no misleading recommendation
    assert secs["weaker"] and all(r.section == "weaker" and r.relevance_score >= 10 for r in secs["weaker"])
    assert all(r.relevance_score < 50 for r in secs["weaker"])
