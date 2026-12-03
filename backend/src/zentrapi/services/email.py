from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol, cast

from fastapi import Request

from ..config import Settings


class EmailDeliveryError(RuntimeError):
    """Raised when a transactional message cannot be delivered."""


class EmailSender(Protocol):
    def send_password_reset(self, recipient: str, reset_url: str) -> None: ...

    def send_invitation(
        self,
        recipient: str,
        organization_name: str,
        role: str,
        invitation_url: str,
    ) -> None: ...


class DevelopmentEmailSender:
    """Leaves delivery to the development token returned by local/test APIs."""

    def send_password_reset(self, recipient: str, reset_url: str) -> None:
        del recipient, reset_url

    def send_invitation(
        self,
        recipient: str,
        organization_name: str,
        role: str,
        invitation_url: str,
    ) -> None:
        del recipient, organization_name, role, invitation_url


class SMTPEmailSender:
    def __init__(self, settings: Settings) -> None:
        if settings.smtp_host is None:
            raise ValueError("SMTP host is required")
        self.host = settings.smtp_host
        self.port = settings.smtp_port
        self.username = settings.smtp_username
        self.password = settings.smtp_password
        self.from_address = settings.email_from
        self.starttls = settings.smtp_starttls
        self.use_tls = settings.smtp_use_tls
        self.timeout = settings.smtp_timeout_seconds

    def _send(self, recipient: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self.from_address
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)
        try:
            if self.use_tls:
                client: smtplib.SMTP = smtplib.SMTP_SSL(
                    self.host,
                    self.port,
                    timeout=self.timeout,
                    context=ssl.create_default_context(),
                )
            else:
                client = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
            with client:
                client.ehlo()
                if self.starttls:
                    client.starttls(context=ssl.create_default_context())
                    client.ehlo()
                if self.username is not None and self.password is not None:
                    client.login(self.username, self.password)
                client.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailDeliveryError("transactional email delivery failed") from exc

    def send_password_reset(self, recipient: str, reset_url: str) -> None:
        self._send(
            recipient,
            "Reset your Zentrapi password",
            "A password reset was requested for your Zentrapi account.\n\n"
            f"Use this single-use link within 30 minutes:\n{reset_url}\n\n"
            "If you did not request this change, you can ignore this message.",
        )

    def send_invitation(
        self,
        recipient: str,
        organization_name: str,
        role: str,
        invitation_url: str,
    ) -> None:
        safe_organization_name = " ".join(organization_name.splitlines()).strip()
        readable_role = role.replace("_", " ")
        self._send(
            recipient,
            f"Join {safe_organization_name} on Zentrapi",
            f"You were invited to {safe_organization_name} with the {readable_role} role.\n\n"
            f"Use this single-use link within seven days:\n{invitation_url}\n\n"
            "If you were not expecting this invitation, you can ignore this message.",
        )


def build_email_sender(settings: Settings) -> EmailSender:
    if settings.smtp_host is None:
        return DevelopmentEmailSender()
    return SMTPEmailSender(settings)


def get_email_sender(request: Request) -> EmailSender:
    return cast(EmailSender, request.app.state.email_sender)
