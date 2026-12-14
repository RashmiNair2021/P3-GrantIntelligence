"""SMTP email + optional Telegram / WhatsApp senders. All are no-ops unless configured."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import requests

from config.settings import get_settings

log = logging.getLogger(__name__)


def send_email(to: str, subject: str, body: str, unsubscribe_url: str | None = None) -> bool:
    s = get_settings()
    if not (s.smtp_host and s.smtp_user and to):
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    if unsubscribe_url:
        msg["List-Unsubscribe"] = f"<{unsubscribe_url}>"
        body += f"\n\nUnsubscribe: {unsubscribe_url}"
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
        return True
    except Exception as e:
        log.warning("Email to %s failed: %s", to, e)
        return False


def send_telegram(chat_id: str, text: str) -> bool:
    token = get_settings().telegram_bot_token
    if not (token and chat_id):
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat_id, "text": text[:4000]}, timeout=15)
        return r.ok
    except requests.RequestException:
        return False


def send_whatsapp(phone: str, text: str) -> bool:
    """Generic approved WhatsApp Business API provider (e.g., Meta Cloud API / Gupshup)."""
    s = get_settings()
    if not (s.whatsapp_api_url and s.whatsapp_api_token and phone):
        return False
    try:
        r = requests.post(s.whatsapp_api_url, headers={"Authorization": f"Bearer {s.whatsapp_api_token}"},
                          json={"to": phone, "type": "text", "text": {"body": text[:1000]}}, timeout=15)
        return r.ok
    except requests.RequestException:
        return False
