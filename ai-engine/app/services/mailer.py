"""Sending email (password reset, email verification) over SMTP.

Any SMTP provider works: Brevo, Mailjet, Gmail, or the host's own server.
Email is off until SMTP_HOST is set; the app then keeps working, but no
message leaves the server (the endpoints still answer the same way).

    SMTP_HOST=smtp-relay.brevo.com
    SMTP_PORT=587                  # 465 means implicit TLS
    SMTP_USERNAME=...
    SMTP_PASSWORD=...              # from the environment, never committed
    SMTP_FROM="JobMatch AI <no-reply@example.com>"
    SMTP_STARTTLS=true
    APP_PUBLIC_URL=https://jobmatch.example.com   # links in emails point here

On hosts that block outbound SMTP ports (Render's free plan blocks 25, 465
and 587), send through Brevo's HTTPS API instead; it takes priority over SMTP
when its key is set:

    BREVO_API_KEY=...              # from the environment, never committed
    SMTP_FROM="JobMatch AI <you@example.com>"   # a sender verified in Brevo

or through Mailjet's HTTPS API (used when its two keys are set and Brevo's is not):

    MAILJET_API_KEY=...
    MAILJET_SECRET_KEY=...         # from the environment, never committed

Message bodies carry single-use links. They are never logged.
"""

from __future__ import annotations

import logging
import os
import smtplib
import ssl
from collections.abc import Mapping
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import parseaddr
from functools import lru_cache
from typing import Protocol

import httpx

logger = logging.getLogger("jobmatch.mail")

DEFAULT_SENDER = "JobMatch AI <no-reply@localhost>"
DEFAULT_PUBLIC_URL = "http://localhost:4200"
BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"
MAILJET_SEND_URL = "https://api.mailjet.com/v3.1/send"


@dataclass(frozen=True, slots=True)
class MailSettings:
    host: str = ""
    port: int = 587
    username: str = ""
    password: str = ""
    sender: str = DEFAULT_SENDER
    starttls: bool = True
    public_url: str = DEFAULT_PUBLIC_URL
    timeout_seconds: int = 20
    brevo_api_key: str = ""
    mailjet_api_key: str = ""
    mailjet_secret_key: str = ""

    @property
    def mailjet_enabled(self) -> bool:
        return bool(self.mailjet_api_key and self.mailjet_secret_key)

    @property
    def enabled(self) -> bool:
        return bool(self.host or self.brevo_api_key or self.mailjet_enabled)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> MailSettings:
        env = os.environ if env is None else env
        try:
            port = int(env.get("SMTP_PORT") or 587)
        except ValueError:
            port = 587
        return cls(
            host=(env.get("SMTP_HOST") or "").strip(),
            port=port,
            username=(env.get("SMTP_USERNAME") or "").strip(),
            password=env.get("SMTP_PASSWORD") or "",
            sender=(env.get("SMTP_FROM") or DEFAULT_SENDER).strip(),
            starttls=(env.get("SMTP_STARTTLS") or "true").strip().casefold() not in {"0", "false", "no", "off"},
            public_url=(env.get("APP_PUBLIC_URL") or DEFAULT_PUBLIC_URL).strip().rstrip("/"),
            brevo_api_key=(env.get("BREVO_API_KEY") or "").strip(),
            mailjet_api_key=(env.get("MAILJET_API_KEY") or "").strip(),
            mailjet_secret_key=(env.get("MAILJET_SECRET_KEY") or "").strip(),
        )


class Mailer(Protocol):
    settings: MailSettings

    def send(self, *, to: str, subject: str, text: str) -> None: ...


class SmtpMailer:
    def __init__(self, settings: MailSettings) -> None:
        self.settings = settings

    def send(self, *, to: str, subject: str, text: str) -> None:
        if not self.settings.enabled:
            logger.info("mail_disabled subject=%r (set BREVO_API_KEY, MAILJET_API_KEY/MAILJET_SECRET_KEY or SMTP_HOST to send email)", subject)
            return
        if self.settings.brevo_api_key:
            self._send_brevo(to=to, subject=subject, text=text)
            return
        if self.settings.mailjet_enabled:
            self._send_mailjet(to=to, subject=subject, text=text)
            return
        message = EmailMessage()
        message["From"] = self.settings.sender
        message["To"] = to
        message["Subject"] = subject
        message.set_content(text)
        context = ssl.create_default_context()
        try:
            if self.settings.port == 465:
                with smtplib.SMTP_SSL(self.settings.host, self.settings.port, timeout=self.settings.timeout_seconds, context=context) as smtp:
                    self._deliver(smtp, message)
            else:
                with smtplib.SMTP(self.settings.host, self.settings.port, timeout=self.settings.timeout_seconds) as smtp:
                    if self.settings.starttls:
                        smtp.starttls(context=context)
                    self._deliver(smtp, message)
        except (OSError, smtplib.SMTPException) as exc:
            # The recipient and body stay out of the log: the body holds a link.
            logger.error("mail_send_failed subject=%r error=%s", subject, type(exc).__name__)
            return
        logger.info("mail_sent subject=%r", subject)

    def _send_mailjet(self, *, to: str, subject: str, text: str) -> None:
        name, address = parseaddr(self.settings.sender)
        sender = {"Email": address or self.settings.sender}
        if name:
            sender["Name"] = name
        try:
            response = httpx.post(
                MAILJET_SEND_URL,
                auth=(self.settings.mailjet_api_key, self.settings.mailjet_secret_key),
                json={
                    "Messages": [
                        {
                            "From": sender,
                            "To": [{"Email": to}],
                            "Subject": subject,
                            "TextPart": text,
                        }
                    ]
                },
                timeout=self.settings.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            logger.error("mail_send_failed provider=mailjet subject=%r error=%s", subject, type(exc).__name__)
            return
        if response.status_code >= 400:
            # Mailjet's error body names the problem (e.g. an unverified sender); it holds no secret.
            logger.error(
                "mail_send_failed provider=mailjet subject=%r status=%s detail=%s",
                subject,
                response.status_code,
                response.text[:300],
            )
            return
        logger.info("mail_sent provider=mailjet subject=%r", subject)

    def _send_brevo(self, *, to: str, subject: str, text: str) -> None:
        name, address = parseaddr(self.settings.sender)
        sender = {"email": address or self.settings.sender}
        if name:
            sender["name"] = name
        try:
            response = httpx.post(
                BREVO_SEND_URL,
                headers={"api-key": self.settings.brevo_api_key, "accept": "application/json"},
                json={
                    "sender": sender,
                    "to": [{"email": to}],
                    "subject": subject,
                    "textContent": text,
                },
                timeout=self.settings.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            logger.error("mail_send_failed provider=brevo subject=%r error=%s", subject, type(exc).__name__)
            return
        if response.status_code >= 400:
            # Brevo's error body names the problem (e.g. an unverified sender); it holds no secret.
            logger.error(
                "mail_send_failed provider=brevo subject=%r status=%s detail=%s",
                subject,
                response.status_code,
                response.text[:300],
            )
            return
        logger.info("mail_sent provider=brevo subject=%r", subject)

    def _deliver(self, smtp: smtplib.SMTP, message: EmailMessage) -> None:
        if self.settings.username:
            smtp.login(self.settings.username, self.settings.password)
        smtp.send_message(message)


@lru_cache(maxsize=1)
def _mailer() -> SmtpMailer:
    return SmtpMailer(MailSettings.from_env())


def get_mailer() -> Mailer:
    """FastAPI dependency; tests override it with a recording fake."""
    return _mailer()
