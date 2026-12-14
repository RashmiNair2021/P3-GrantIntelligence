from datetime import date

from database.schemas import FundingSchema, StartupProfileSchema
from intelligence.eligibility_engine import evaluate
from intelligence.ranking_engine import relevance

T = date(2026, 12, 14)
BASE = dict(scheme_name="Startup Grant", funding_agency="A", applicant_types=["Startups"],
            eligibility_criteria=["Startups incorporated in India"], closing_date=date(2027, 1, 31))


def P(**kw):
    d = dict(startup_idea="x", domains=["Artificial Intelligence"], incorporation_status=True, dpiit_recognition=True,
             entity_type="Private Limited Company", startup_age_years=2)
    d.update(kw)
    return StartupProfileSchema(**d)


def test_green_when_all_verified():
    s = FundingSchema(**BASE, incorporation_required=True, dpiit_recognition_required=True)
    assert evaluate(s, P(), T).status == "GREEN"


def test_unknown_info_is_yellow_not_invented():
    s = FundingSchema(**BASE, dpiit_recognition_required=True)
    r = evaluate(s, P(dpiit_recognition=None), T)
    assert r.status == "YELLOW"
    c = next(c for c in r.checks if c.criterion == "DPIIT recognition")
    assert c.result == "unknown" and c.user_status == "Not provided"


def test_conditional_is_orange():
    s = FundingSchema(**BASE, incubator_required=True)
    assert evaluate(s, P(incubation_status=False), T).status == "ORANGE"


def test_failed_mandatory_is_red_and_never_overridden_by_relevance():
    s = FundingSchema(**BASE, maximum_startup_age_years=3, research_domains=["Artificial Intelligence"])
    p = P(startup_age_years=8)
    rep = evaluate(s, p, T)
    assert rep.status == "RED"
    score, _, _ = relevance(p, s, semantic=1.0, readiness_score=100)
    assert score > 60 and rep.status == "RED"  # high relevance does not change eligibility


def test_expired_call_is_red():
    s = FundingSchema(**{**BASE, "closing_date": date(2026, 12, 1)})
    assert evaluate(s, P(), T).status == "RED"


def test_geography_mismatch_red():
    s = FundingSchema(**BASE, geographical_restrictions=["Kerala"])
    assert evaluate(s, P(location="Maharashtra"), T).status == "RED"


def test_academic_only_never_direct_for_startup():
    s = FundingSchema(scheme_name="Core Research Grant", funding_agency="A",
                      applicant_types=["Academic Institutions", "Individual Researchers / Faculty"],
                      eligibility_criteria=["PI must be faculty"], closing_date=date(2027, 1, 31))
    r = evaluate(s, P(), T)
    assert r.direct_startup_funding is False and r.status == "ORANGE"
    assert evaluate(s, P(entity_type="Academic Institution"), T).status == "GREEN"


def test_no_extracted_criteria_is_grey():
    s = FundingSchema(scheme_name="Unknown", funding_agency="A", closing_date=date(2027, 1, 31))
    assert evaluate(s, P(), T).status == "GREY"


def test_unknown_relevance_inputs_reduce_coverage():
    s = FundingSchema(**BASE, research_domains=["Artificial Intelligence"], maximum_funding_inr=5e6, startup_stage=["MVP"])
    _, _, cov_full = relevance(P(funding_required_inr=2e6, stage="MVP"), s, 0.8, 50)
    _, _, cov_low = relevance(P(), s, 0.8, 50)
    assert cov_low < cov_full
