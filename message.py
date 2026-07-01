"""Email message model and MIME building."""
from __future__ import annotations

import mimetypes
import re
from dataclasses import dataclass, field
from email.message import EmailMessage as _MIMEMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email(address: str) -> str:
    """Return the bare address part, raising ValueError if invalid."""
    addr = address.strip()
    # Allow "Name <addr>" form
    match = re.search(r"<([^>]+)>", addr)
    bare = match.group(1).strip() if match else addr
    if not _EMAIL_RE.match(bare):
        raise ValueError(f"Invalid email address: {address!r}")
    return bare


@dataclass
class Attachment:
    """A file attachment."""

    filename: str
    content: bytes
    mimetype: str | None = None

    @classmethod
    def from_path(cls, path: str | Path) -> "Attachment":
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(p)
        mime, _ = mimetypes.guess_type(p.name)
        return cls(filename=p.name, content=p.read_bytes(), mimetype=mime)

    @property
    def maintype(self) -> str:
        return (self.mimetype or "application/octet-stream").split("/", 1)[0]

    @property
    def subtype(self) -> str:
        mt = self.mimetype or "application/octet-stream"
        return mt.split("/", 1)[1] if "/" in mt else "octet-stream"


@dataclass
class EmailMessage:
    """A composable email supporting plain text and/or HTML bodies."""

    subject: str
    to: list[str]
    sender: str | None = None
    text_body: str | None = None
    html_body: str | None = None
    cc: list[str] = field(default_factory=list)
    bcc: list[str] = field(default_factory=list)
    reply_to: str | None = None
    attachments: list[Attachment] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if isinstance(self.to, str):
            self.to = [self.to]
        if not self.to:
            raise ValueError("At least one recipient is required")
        if self.text_body is None and self.html_body is None:
            raise ValueError("Provide text_body and/or html_body")
        for addr in self.all_recipients:
            validate_email(addr)

    @property
    def all_recipients(self) -> list[str]:
        return [*self.to, *self.cc, *self.bcc]

    def build(self, default_sender: str | None = None) -> _MIMEMessage:
        """Render to a stdlib MIME message ready for sending."""
        sender = self.sender or default_sender
        if not sender:
            raise ValueError("No sender specified (and no default sender)")
        validate_email(sender)

        msg = _MIMEMessage()
        msg["Subject"] = self.subject
        msg["From"] = sender
        msg["To"] = ", ".join(self.to)
        if self.cc:
            msg["Cc"] = ", ".join(self.cc)
        if self.reply_to:
            msg["Reply-To"] = self.reply_to
        msg["Message-ID"] = make_msgid()
        for key, value in self.headers.items():
            msg[key] = value

        # Body: text, html, or multipart/alternative
        if self.text_body is not None and self.html_body is not None:
            msg.set_content(self.text_body)
            msg.add_alternative(self.html_body, subtype="html")
        elif self.html_body is not None:
            msg.set_content(self.html_body, subtype="html")
        else:
            msg.set_content(self.text_body)

        for att in self.attachments:
            msg.add_attachment(
                att.content,
                maintype=att.maintype,
                subtype=att.subtype,
                filename=att.filename,
            )
        return msg
