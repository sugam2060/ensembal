"""Sending email over SMTP."""

from email.message import EmailMessage

import aiosmtplib

from core.config import get_settings


class Mailer:
    async def send(self, to: str, subject: str, body: str, html: str | None = None) -> None:
        settings = get_settings()
        message = EmailMessage()
        message["From"] = settings.email_from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        if html:
            message.add_alternative(html, subtype="html")
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
            start_tls=settings.smtp_starttls,
            timeout=10,
        )


def get_mailer() -> Mailer:
    return Mailer()
