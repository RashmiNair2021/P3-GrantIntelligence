"""Idea analysis, recommendations, eligibility and assistant endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.security import rate_limited
from database.database_manager import get_opportunity
from database.schemas import FundingSchema, StartupProfileSchema
from intelligence import eligibility_engine, readiness_engine
from intelligence.explanation_engine import answer_question
from intelligence.hybrid_retriever import get_retriever
from intelligence.idea_analyser import analyse_idea, follow_up_questions
from intelligence.recommender import NO_MATCH_MESSAGE, recommend
from voice.language_detection import detect_language
from voice.translation import to_english, translate

router = APIRouter(tags=["recommendations"], dependencies=[Depends(rate_limited)])


class IdeaIn(BaseModel):
    text: str = Field(min_length=10, max_length=6000)
    language: str = "auto"


class RecommendIn(BaseModel):
    profile: StartupProfileSchema
    english_text: str = ""
    response_language: str = "en"


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    profile: StartupProfileSchema | None = None
    opportunity_ids: list[int] | None = None
    language: str = "en"


@router.post("/analyse")
def analyse(body: IdeaIn):
    lang = body.language
    mixed = False
    if lang == "auto":
        lang, _, mixed = detect_language(body.text)
    english, backend = to_english(body.text, lang)
    profile = analyse_idea(english, lang)
    return {"language": lang, "code_mixed": mixed, "english_text": english, "translation_backend": backend,
            "profile": profile.model_dump(), "follow_up_questions": [
                {"field": f, "question": q, "type": t} for f, q, t in follow_up_questions(profile)]}


@router.post("/recommend")
def recommend_ep(body: RecommendIn):
    secs = recommend(body.profile, body.english_text)
    out = {k: [r.model_dump(mode="json") for r in v] for k, v in secs.items()}
    msg = None if secs["active"] else NO_MATCH_MESSAGE
    if msg and body.response_language != "en":
        msg = translate(msg, "en", body.response_language)[0]
    return {"sections": out, "message": msg}


@router.post("/eligibility/{opp_id}")
def eligibility(opp_id: int, profile: StartupProfileSchema):
    o = get_opportunity(opp_id)
    if not o:
        raise HTTPException(404, "Not found")
    s = FundingSchema(**o.data)
    rep = eligibility_engine.evaluate(s, profile)
    score, missing, checklist = readiness_engine.readiness(profile, s, rep)
    return {"eligibility": rep.model_dump(mode="json"), "readiness": score, "checklist": checklist,
            "action_plan": readiness_engine.action_plan(profile, rep, s)}


@router.post("/assistant")
def assistant(body: AskIn):
    q_en = to_english(body.question, body.language)[0] if body.language != "en" else body.question
    chunks = get_retriever().retrieve_chunks(q_en, body.opportunity_ids)
    recs = None
    if body.profile:
        secs = recommend(body.profile)
        recs = secs["active"] or secs["verification_required"]
    ans, cites = answer_question(q_en, chunks, body.profile, recs)
    if body.language != "en":
        ans = translate(ans, "en", body.language)[0]
    return {"answer": ans, "citations": cites}
