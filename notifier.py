"""
Delivers safety alerts to trusted contacts.

HONESTY RULE: every attempt is written to the `outbox` table with its real status
(sent / failed / queued). The app must never tell a user their contacts were notified unless status == 'sent'.

- Email: works when SMTP_HOST and SMTP_FROM are set (SMTP_PORT default 587, STARTTLS; SMTP_USER/SMTP_PASSWORD optional).
- SMS/WhatsApp: no provider is bundled. Set `notifier.SMS_SENDER = fn(phone, text) -> None` (e.g. Twilio or MSG91)
  to enable it. Until then phone-only contacts get status 'queued' (NOT sent).
"""
from __future__ import annotations
import envfile  # noqa: F401
import os, smtplib, ssl
from email.message import EmailMessage
from typing import Callable, Optional

import db

SMS_SENDER: Optional[Callable[[str, str], None]] = None


def email_configured() -> bool:
    return bool(os.environ.get("SMTP_HOST") and os.environ.get("SMTP_FROM"))


def sms_configured() -> bool:
    return SMS_SENDER is not None


def _smtp_send(to_addr: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = os.environ["SMTP_FROM"], to_addr, subject
    msg.set_content(body)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587")), timeout=15) as s:
        s.starttls(context=ssl.create_default_context())
        if os.environ.get("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
        s.send_message(msg)


def _log(user_id, contact_id, channel, to_addr, subject, body, status, error=None) -> None:
    with db.conn() as c:
        c.execute("INSERT INTO outbox (user_id,contact_id,channel,to_addr,subject,body,status,error) "
                  "VALUES (?,?,?,?,?,?,?,?)", (user_id, contact_id, channel, to_addr, subject, body, status, error))


def send(user_id: int, contact, subject: str, body: str) -> list:
    """Try every channel the contact has. Returns [{'channel','status'}]."""
    results = []
    if contact["email"]:
        if email_configured():
            try:
                _smtp_send(contact["email"], subject, body)
                status, err = "sent", None
            except Exception as e:      # never include credentials in the stored error
                status, err = "failed", f"{type(e).__name__}"
        else:
            status, err = "queued", "email is not configured on this server"
        _log(user_id, contact["id"], "email", contact["email"], subject, body, status, err)
        results.append({"channel": "email", "status": status})
    if contact["phone"]:
        if SMS_SENDER is not None:
            try:
                SMS_SENDER(contact["phone"], f"{subject}\n{body}")
                status, err = "sent", None
            except Exception as e:
                status, err = "failed", f"{type(e).__name__}"
        else:
            status, err = "queued", "no SMS provider is configured on this server"
        _log(user_id, contact["id"], "sms", contact["phone"], subject, body, status, err)
        results.append({"channel": "sms", "status": status})
    return results
