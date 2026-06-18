from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


SEVERITY_ORDER = {
    "critical": 4,
    "warning": 3,
    "notice": 2,
    "info": 1,
}

SEVERITY_ALIASES = {
    "critical": "critical",
    "crit": "critical",
    "fatal": "critical",
    "incident": "critical",
    "major": "critical",
    "down": "critical",
    "failed": "critical",
    "failure": "critical",
    "error": "critical",
    "warning": "warning",
    "warn": "warning",
    "degraded": "warning",
    "partial_outage": "warning",
    "partial-outage": "warning",
    "delayed": "warning",
    "queued": "notice",
    "notice": "notice",
    "maintenance": "notice",
    "changed": "notice",
    "updated": "notice",
    "success": "info",
    "healthy": "info",
    "ok": "info",
    "operational": "info",
    "resolved": "info",
    "normal": "info",
    "info": "info",
}


@dataclass(frozen=True)
class OpsEvent:
    source: str
    title: str
    severity: str = "info"
    timestamp: datetime | None = None
    status: str | None = None
    url: str | None = None
    details: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)

    def sort_key(self) -> tuple[int, float, str, str]:
        if self.timestamp is None:
            ts = 0.0
        else:
            ts = self.timestamp.timestamp()
        return (SEVERITY_ORDER.get(self.severity, 0), ts, self.source, self.title)


def normalize_severity(value: Any, fallback: str = "info") -> str:
    if value is None:
        return fallback
    text = str(value).strip().lower().replace(" ", "_")
    return SEVERITY_ALIASES.get(text, fallback)


def parse_timestamp(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        try:
            if value > 10_000_000_000:
                value = value / 1000
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def first_text(mapping: dict[str, Any], keys: tuple[str, ...], default: str = "") -> str:
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return str(value).strip()
    return default


def compact_details(value: Any, limit: int = 240) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, (dict, list)):
        text = str(value)
    else:
        text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return f"{text[: limit - 3].rstrip()}..."

