"""HTML/text template rendering.

Uses Jinja2 when available; otherwise falls back to a minimal
``str.format``-style renderer so the package works with no deps.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

try:
    from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

    _HAS_JINJA = True
except ImportError:  # pragma: no cover - exercised via fallback tests
    _HAS_JINJA = False


class TemplateRenderer(Protocol):
    def render(self, template_name: str, **context: Any) -> str: ...
    def render_string(self, source: str, **context: Any) -> str: ...


class SimpleRenderer:
    """Dependency-free renderer using ``str.format_map``.

    Templates use ``{name}`` placeholders. Missing keys raise KeyError.
    """

    def __init__(self, template_dir: str | Path | None = None) -> None:
        self.template_dir = Path(template_dir) if template_dir else None

    def render_string(self, source: str, **context: Any) -> str:
        return source.format_map(_StrictDict(context))

    def render(self, template_name: str, **context: Any) -> str:
        if self.template_dir is None:
            raise ValueError("No template_dir configured")
        path = self.template_dir / template_name
        return self.render_string(path.read_text(encoding="utf-8"), **context)


class _StrictDict(dict):
    def __missing__(self, key: str) -> Any:  # noqa: D401
        raise KeyError(f"Missing template variable: {key!r}")


class JinjaRenderer:
    """Jinja2-backed renderer with autoescaping for HTML."""

    def __init__(self, template_dir: str | Path | None = None) -> None:
        loader = FileSystemLoader(str(template_dir)) if template_dir else None
        self.env = Environment(
            loader=loader,
            autoescape=select_autoescape(["html", "htm", "xml"]),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def render_string(self, source: str, **context: Any) -> str:
        return self.env.from_string(source).render(**context)

    def render(self, template_name: str, **context: Any) -> str:
        if self.env.loader is None:
            raise ValueError("No template_dir configured")
        return self.env.get_template(template_name).render(**context)


def get_renderer(template_dir: str | Path | None = None) -> TemplateRenderer:
    """Return the best available renderer."""
    if _HAS_JINJA:
        return JinjaRenderer(template_dir)
    return SimpleRenderer(template_dir)
