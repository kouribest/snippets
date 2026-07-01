"""SMTP configuration."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class SMTPConfig:
    """Immutable SMTP connection settings."""

    host: str
    port: int = 587
    username: str | None = None
    password: str | None = None
    use_tls: bool = True          # STARTTLS on a plaintext port (e.g. 587)
    use_ssl: bool = False         # implicit TLS (e.g. 465)
    timeout: float = 30.0
    default_sender: str | None = None

    def __post_init__(self) -> None:
        if not self.host:
            raise ValueError("SMTP host is required")
        if not (0 < self.port < 65536):
            raise ValueError(f"Invalid port: {self.port}")
        if self.use_tls and self.use_ssl:
            raise ValueError("use_tls and use_ssl are mutually exclusive")

    @classmethod
    def from_env(cls, prefix: str = "SMTP_") -> "SMTPConfig":
        """Build config from environment variables."""
        def _bool(key: str, default: bool) -> bool:
            val = os.environ.get(prefix + key)
            if val is None:
                return default
            return val.strip().lower() in {"1", "true", "yes", "on"}

        host = os.environ.get(prefix + "HOST", "")
        return cls(
            host=host,
            port=int(os.environ.get(prefix + "PORT", "587")),
            username=os.environ.get(prefix + "USERNAME"),
            password=os.environ.get(prefix + "PASSWORD"),
            use_tls=_bool("USE_TLS", True),
            use_ssl=_bool("USE_SSL", False),
            timeout=float(os.environ.get(prefix + "TIMEOUT", "30")),
            default_sender=os.environ.get(prefix + "SENDER"),
        )
