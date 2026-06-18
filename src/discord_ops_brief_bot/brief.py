from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from .clients import EndpointResult
from .events import OpsEvent, SEVERITY_ORDER


@dataclass(frozen=True)
class BriefSection:
    title: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Brief:
    title: str
    generated_at: datetime
    risk_level: str
    overview_lines: tuple[str, ...]
    sections: tuple[BriefSection, ...]


def build_brief(
    results: Iterable[EndpointResult],
    title: str = "Operations Brief",
    max_events: int = 8,
    now: datetime | None = None,
) -> Brief:
    generated_at = now or datetime.now(timezone.utc)
    result_list = tuple(results)
    events = [event for result in result_list for event in result.events]
    failures = [result for result in result_list if not result.ok]
    highlighted = sorted(events, key=lambda event: event.sort_key(), reverse=True)[:max_events]

    counts = {severity: 0 for severity in ("critical", "warning", "notice", "info")}
    for event in events:
        counts[event.severity] = counts.get(event.severity, 0) + 1

    risk_level = _risk_level(events, failures)
    overview = (
        f"Risk: {risk_level}",
        f"Sources: {sum(1 for result in result_list if result.ok)}/{len(result_list)} collected",
        f"Events: {len(events)} total, {counts['critical']} critical, {counts['warning']} warning, {counts['notice']} notice",
    )

    sections: list[BriefSection] = []
    if failures:
        sections.append(
            BriefSection(
                title="Collection Warnings",
                lines=tuple(f"- {result.endpoint.name}: {result.error or 'collection failed'}" for result in failures),
            )
        )

    if highlighted:
        sections.append(
            BriefSection(
                title="Top Events",
                lines=tuple(format_event(event) for event in highlighted),
            )
        )
    else:
        sections.append(
            BriefSection(
                title="Top Events",
                lines=("- No reportable endpoint events.",),
            )
        )

    by_source: list[str] = []
    for result in result_list:
        status = "ok" if result.ok else "failed"
        by_source.append(f"- {result.endpoint.name}: {status}, {len(result.events)} parsed event(s)")
    sections.append(BriefSection(title="Source Health", lines=tuple(by_source)))

    return Brief(
        title=title,
        generated_at=generated_at,
        risk_level=risk_level,
        overview_lines=overview,
        sections=tuple(sections),
    )


def render_brief_markdown(brief: Brief) -> str:
    lines = [
        f"**{brief.title}**",
        f"Generated: {brief.generated_at.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        *brief.overview_lines,
    ]
    for section in brief.sections:
        lines.extend(["", f"**{section.title}**", *section.lines])
    return "\n".join(lines).strip()


def format_event(event: OpsEvent) -> str:
    severity = event.severity.upper()
    time_text = ""
    if event.timestamp is not None:
        time_text = f" [{event.timestamp.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}]"
    detail = f" - {event.details}" if event.details else ""
    url = f" ({event.url})" if event.url else ""
    return f"- [{severity}] {event.source}: {event.title}{time_text}{detail}{url}"


def _risk_level(events: list[OpsEvent], failures: list[EndpointResult]) -> str:
    if any(event.severity == "critical" for event in events):
        return "critical"
    if failures or any(event.severity == "warning" for event in events):
        return "warning"
    if any(SEVERITY_ORDER.get(event.severity, 0) >= SEVERITY_ORDER["notice"] for event in events):
        return "notice"
    return "normal"

