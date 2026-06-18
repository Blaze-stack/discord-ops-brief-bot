from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from typing import Any, Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import EndpointConfig
from .events import OpsEvent, compact_details, first_text, normalize_severity, parse_timestamp


JsonFetcher = Callable[[EndpointConfig], Any]


@dataclass(frozen=True)
class EndpointResult:
    endpoint: EndpointConfig
    ok: bool
    events: tuple[OpsEvent, ...] = ()
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    error: str | None = None


class JsonEndpointClient:
    def __init__(self, fetch_json: JsonFetcher | None = None):
        self._fetch_json = fetch_json or fetch_json_via_urllib

    def fetch_endpoint(self, endpoint: EndpointConfig) -> EndpointResult:
        try:
            payload = self._fetch_json(endpoint)
            events = tuple(parse_endpoint_payload(endpoint, payload)[: endpoint.max_items])
            return EndpointResult(endpoint=endpoint, ok=True, events=events)
        except Exception as exc:  # noqa: BLE001 - endpoint errors should not stop the brief
            return EndpointResult(endpoint=endpoint, ok=False, error=_safe_error(exc))

    def fetch_all(self, endpoints: Iterable[EndpointConfig]) -> tuple[EndpointResult, ...]:
        return tuple(self.fetch_endpoint(endpoint) for endpoint in endpoints)


def fetch_json_via_urllib(endpoint: EndpointConfig) -> Any:
    request = Request(
        endpoint.url,
        headers={
            "Accept": "application/json",
            "User-Agent": "discord-ops-brief-bot/0.1",
            **endpoint.resolved_headers(),
        },
        method="GET",
    )
    with urlopen(request, timeout=endpoint.timeout_seconds) as response:  # nosec B310 - configured ops URLs only
        body = response.read()
    return json.loads(body.decode("utf-8"))


def parse_endpoint_payload(endpoint: EndpointConfig, payload: Any) -> list[OpsEvent]:
    if endpoint.type == "chainlog":
        return parse_chainlog(endpoint.name, payload)
    if endpoint.type == "public_ops_status":
        return parse_public_ops_status(endpoint.name, payload)
    if endpoint.type == "edgepower":
        return parse_edgepower(endpoint.name, payload)
    if endpoint.type == "market_data":
        return parse_market_data(endpoint.name, payload)
    return parse_generic_events(endpoint.name, payload)


def parse_chainlog(source: str, payload: Any) -> list[OpsEvent]:
    events: list[OpsEvent] = []
    for item in _items_from_payload(payload, ("entries", "events", "changes", "items", "data")):
        if not isinstance(item, dict):
            continue
        title = first_text(item, ("title", "summary", "message", "change", "id"), "Chainlog entry")
        status = first_text(item, ("status", "state", "kind", "type"), None)
        severity = normalize_severity(item.get("severity") or item.get("level") or status, fallback="notice")
        timestamp = parse_timestamp(item.get("timestamp") or item.get("created_at") or item.get("time") or item.get("date"))
        events.append(
            OpsEvent(
                source=source,
                title=title,
                severity=severity,
                timestamp=timestamp,
                status=status,
                url=_first_url(item),
                details=compact_details(item.get("details") or item.get("description") or item.get("body")),
                tags=_tags(item),
            )
        )
    return events


def parse_public_ops_status(source: str, payload: Any) -> list[OpsEvent]:
    events: list[OpsEvent] = []
    if isinstance(payload, dict):
        incidents = payload.get("incidents")
        if isinstance(incidents, list):
            for item in incidents:
                if not isinstance(item, dict):
                    continue
                status = first_text(item, ("status", "state", "impact"), None)
                events.append(
                    OpsEvent(
                        source=source,
                        title=first_text(item, ("name", "title", "summary"), "Status incident"),
                        severity=normalize_severity(item.get("impact") or status, fallback="warning"),
                        timestamp=parse_timestamp(item.get("started_at") or item.get("created_at") or item.get("updated_at")),
                        status=status,
                        url=_first_url(item),
                        details=compact_details(item.get("message") or item.get("body") or item.get("description")),
                        tags=("incident",),
                    )
                )

        components = payload.get("components")
        if isinstance(components, list):
            for item in components:
                if not isinstance(item, dict):
                    continue
                status = first_text(item, ("status", "state"), "unknown")
                if normalize_severity(status, fallback="warning") == "info":
                    continue
                events.append(
                    OpsEvent(
                        source=source,
                        title=f"{first_text(item, ('name', 'component', 'id'), 'Component')} is {status}",
                        severity=normalize_severity(status, fallback="warning"),
                        timestamp=parse_timestamp(item.get("updated_at") or item.get("timestamp")),
                        status=status,
                        details=compact_details(item.get("description")),
                        tags=("component",),
                    )
                )

        status_text = _extract_overall_status(payload)
        if status_text and normalize_severity(status_text, fallback="warning") != "info":
            events.append(
                OpsEvent(
                    source=source,
                    title=f"Overall status is {status_text}",
                    severity=normalize_severity(status_text, fallback="warning"),
                    timestamp=parse_timestamp(payload.get("updated_at") or payload.get("timestamp")),
                    status=status_text,
                    tags=("overall",),
                )
            )

    if events:
        return events
    return parse_generic_events(source, payload)


def parse_edgepower(source: str, payload: Any) -> list[OpsEvent]:
    events: list[OpsEvent] = []
    for item in _items_from_payload(payload, ("alerts", "jobs", "tasks", "nodes", "workers", "events", "items")):
        if not isinstance(item, dict):
            continue
        status = first_text(item, ("status", "state", "health", "phase"), None)
        severity = normalize_severity(item.get("severity") or item.get("level") or status, fallback="info")
        if status and severity == "info" and str(status).lower() not in {"ok", "healthy", "success", "running", "ready"}:
            severity = "notice"
        title = first_text(item, ("title", "name", "task", "job", "node", "worker", "id"), "EdgePower event")
        if status and status.lower() not in title.lower():
            title = f"{title}: {status}"
        events.append(
            OpsEvent(
                source=source,
                title=title,
                severity=severity,
                timestamp=parse_timestamp(item.get("timestamp") or item.get("updated_at") or item.get("created_at")),
                status=status,
                url=_first_url(item),
                details=compact_details(item.get("details") or item.get("message") or item.get("description")),
                tags=_tags(item),
            )
        )
    return events


def parse_market_data(source: str, payload: Any) -> list[OpsEvent]:
    events: list[OpsEvent] = []
    for item in _items_from_payload(payload, ("alerts", "markets", "symbols", "assets", "items", "data")):
        if not isinstance(item, dict):
            continue
        symbol = first_text(item, ("symbol", "ticker", "asset", "name", "id"), "Market")
        price = item.get("price") or item.get("last") or item.get("mark")
        change = item.get("change_percent") or item.get("change_pct") or item.get("percent_change")
        severity = normalize_severity(item.get("severity") or item.get("status"), fallback="info")
        change_value = _as_float(change)
        if change_value is not None:
            abs_change = abs(change_value)
            if abs_change >= 10:
                severity = "critical"
            elif abs_change >= 5 and severity == "info":
                severity = "warning"
            elif abs_change >= 2 and severity == "info":
                severity = "notice"
        title_bits = [symbol]
        if price is not None:
            title_bits.append(f"price {price}")
        if change_value is not None:
            title_bits.append(f"change {change_value:+.2f}%")
        events.append(
            OpsEvent(
                source=source,
                title=" - ".join(title_bits),
                severity=severity,
                timestamp=parse_timestamp(item.get("timestamp") or item.get("time") or item.get("updated_at")),
                status=_optional_status(item),
                url=_first_url(item),
                details=compact_details(item.get("note") or item.get("message") or item.get("details")),
                tags=("market",),
            )
        )
    return events


def parse_generic_events(source: str, payload: Any) -> list[OpsEvent]:
    events: list[OpsEvent] = []
    for item in _items_from_payload(payload, ("events", "items", "results", "data", "entries")):
        if not isinstance(item, dict):
            continue
        status = first_text(item, ("status", "state"), None)
        events.append(
            OpsEvent(
                source=source,
                title=first_text(item, ("title", "name", "summary", "message", "id"), "Event"),
                severity=normalize_severity(item.get("severity") or item.get("level") or status, fallback="info"),
                timestamp=parse_timestamp(item.get("timestamp") or item.get("created_at") or item.get("updated_at")),
                status=status,
                url=_first_url(item),
                details=compact_details(item.get("details") or item.get("description") or item.get("body")),
                tags=_tags(item),
            )
        )
    return events


def _items_from_payload(payload: Any, keys: tuple[str, ...]) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            nested = value.get("items") or value.get("events") or value.get("data")
            if isinstance(nested, list):
                return nested
    return [payload]


def _extract_overall_status(payload: dict[str, Any]) -> str | None:
    status = payload.get("status")
    if isinstance(status, dict):
        return first_text(status, ("indicator", "description", "status", "state"), None)
    if status:
        return str(status)
    return first_text(payload, ("indicator", "state", "health"), None)


def _first_url(item: dict[str, Any]) -> str | None:
    return first_text(item, ("url", "link", "html_url", "permalink"), None)


def _tags(item: dict[str, Any]) -> tuple[str, ...]:
    value = item.get("tags") or item.get("labels") or ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list):
        return tuple(str(part) for part in value)
    return ()


def _as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace("%", ""))
    except ValueError:
        return None


def _optional_status(item: dict[str, Any]) -> str | None:
    status = item.get("status")
    if status in (None, ""):
        return None
    return str(status)


def _safe_error(exc: Exception) -> str:
    if isinstance(exc, HTTPError):
        return f"HTTP {exc.code}"
    if isinstance(exc, URLError):
        return "URL error"
    return exc.__class__.__name__

