"""The mail service: connection management and sending."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage as _MIMEMessage
from pathlib import Path
from typing import Any

from .config import SMTPConfig
from .message import EmailMessage
from .templating import TemplateRenderer, get_renderer

logger = logging.getLogger("mail_service")


class MailServiceError(Exception):
    """Base error for the mail service."""


class MailConnectionError(MailServiceError):
    """Raised when the SMTP connection cannot be established."""


class MailSendError(MailServiceError):
    """Raised when a message is rejected or fails to send."""


class MailService:
    """Send emails over SMTP with optional template rendering.

    Can be used per-call (opens/closes a connection each send) or as a
    context manager to reuse one connection for several messages.
    """

    def __init__(
        self,
        config: SMTPConfig,
        renderer: TemplateRenderer | None = None,
        template_dir: str | Path | None = None,
    ) -> None:
        self.config = config
        self.renderer = renderer or get_renderer(template_dir)
        self._client: smtplib.SMTP | None = None

    # -- connection handling ------------------------------------------------
    def connect(self) -> smtplib.SMTP:
        """Open and authenticate an SMTP connection."""
        cfg = self.config
        try:
            if cfg.use_ssl:
                context = ssl.create_default_context()
                client: smtplib.SMTP = smtplib.SMTP_SSL(
                    cfg.host, cfg.port, timeout=cfg.timeout, context=context
                )
            else:
                client = smtplib.SMTP(cfg.host, cfg.port, timeout=cfg.timeout)
                client.ehlo()
                if cfg.use_tls:
                    client.starttls(context=ssl.create_default_context())
                    client.ehlo()
            if cfg.username and cfg.password:
                client.login(cfg.username, cfg.password)
        except (smtplib.SMTPException, OSError) as exc:
            raise MailConnectionError(f"Could not connect to SMTP: {exc}") from exc
        self._client = client
        return client

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.quit()
            except smtplib.SMTPException:
                self._client.close()
            finally:
                self._client = None

    def __enter__(self) -> "MailService":
        self.connect()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- sending ------------------------------------------------------------
    def send(self, message: EmailMessage) -> dict[str, tuple[int, bytes]]:
        """Send a prebuilt EmailMessage.

        Returns the dict of refused recipients (empty on full success),
        mirroring ``smtplib.SMTP.send_message``.
        """
        mime = message.build(default_sender=self.config.default_sender)
        return self._dispatch(mime, message.all_recipients)

    def send_template(
        self,
        *,
        subject: str,
        to: list[str] | str,
        html_template: str | None = None,
        text_template: str | None = None,
        context: dict[str, Any] | None = None,
        sender: str | None = None,
        **message_kwargs: Any,
    ) -> dict[str, tuple[int, bytes]]:
        """Render templates by name, then build and send the email."""
        ctx = context or {}
        html_body = (
            self.renderer.render(html_template, **ctx) if html_template else None
        )
        text_body = (
            self.renderer.render(text_template, **ctx) if text_template else None
        )
        message = EmailMessage(
            subject=subject,
            to=[to] if isinstance(to, str) else to,
            sender=sender,
            html_body=html_body,
            text_body=text_body,
            **message_kwargs,
        )
        return self.send(message)

    def send_html_string(
        self,
        *,
        subject: str,
        to: list[str] | str,
        html_source: str,
        context: dict[str, Any] | None = None,
        sender: str | None = None,
        **message_kwargs: Any,
    ) -> dict[str, tuple[int, bytes]]:
        """Render an inline HTML template string, then send."""
        html_body = self.renderer.render_string(html_source, **(context or {}))
        message = EmailMessage(
            subject=subject,
            to=[to] if isinstance(to, str) else to,
            sender=sender,
            html_body=html_body,
            **message_kwargs,
        )
        return self.send(message)

    # -- internal -----------------------------------------------------------
    def _dispatch(
        self, mime: _MIMEMessage, recipients: list[str]
    ) -> dict[str, tuple[int, bytes]]:
        owns_connection = self._client is None
        client = self._client or self.connect()
        try:
            refused = client.send_message(mime, to_addrs=recipients)
            logger.info("Sent %r to %d recipient(s)", mime["Subject"], len(recipients))
            return refused
        except smtplib.SMTPRecipientsRefused as exc:
            raise MailSendError(f"All recipients refused: {exc.recipients}") from exc
        except smtplib.SMTPException as exc:
            raise MailSendError(f"Failed to send message: {exc}") from exc
        finally:
            if owns_connection:
                self.close()
