"""FastAPI backend. Run: uvicorn api.main:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import logging

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, EmailStr

from api import grants, recommendations, voice
from api.security import issue_token, rate_limited, require_admin, require_user
from config.settings import get_settings
from database.database_manager import (admin_stats, audit, authenticate, create_user, delete_user_data,
                                       init_db)

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="P3 Grant Intelligence API", version="1.0.0",
              description="Speak Your Idea. Discover Your Funding.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(grants.router)
app.include_router(recommendations.router)
app.include_router(voice.router)


@app.on_event("startup")
def _startup():
    init_db()
    if get_settings().environment == "production":
        from scheduler.scheduler import start_scheduler
        start_scheduler()


@app.get("/health")
def health():
    from intelligence.llm_client import ollama_available
    from voice.speech_to_text import whisper_available
    return {"status": "ok", "llm": ollama_available(), "server_asr": whisper_available()}


class Register(BaseModel):
    email: EmailStr
    password: str
    full_name: str = ""
    consent: bool = False


class Login(BaseModel):
    email: EmailStr
    password: str


@app.post("/auth/register", dependencies=[Depends(rate_limited)])
def register(body: Register):
    if not body.consent:
        raise HTTPException(400, "Consent is required to store account information.")
    try:
        u = create_user(body.email, body.password, body.full_name, consent=True)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"token": issue_token(u.id, u.role)}


@app.post("/auth/login", dependencies=[Depends(rate_limited)])
def login(body: Login):
    u = authenticate(body.email, body.password)
    if not u:
        raise HTTPException(401, "Invalid credentials")
    return {"token": issue_token(u.id, u.role), "role": u.role}


@app.delete("/me")
def delete_me(user: dict = Depends(require_user)):
    delete_user_data(user["uid"])
    return {"deleted": True}


@app.get("/admin/stats")
def admin_dashboard(_: dict = Depends(require_admin)):
    return admin_stats()


@app.post("/admin/scrape")
def admin_scrape(bg: BackgroundTasks, sources: list[str] | None = None, user: dict = Depends(require_admin)):
    from scrapers.scraper_manager import run_all
    audit(f"user:{user['uid']}", "run_scraper", ",".join(sources or ["ALL"]))
    bg.add_task(run_all, sources)
    return {"started": True}


@app.get("/notifications/unsubscribe/{token}", response_class=PlainTextResponse)
def unsubscribe(token: str):
    from notifications.notification_manager import unsubscribe as unsub
    return "You have been unsubscribed from P3 alerts." if unsub(token) else "Link not recognised."
