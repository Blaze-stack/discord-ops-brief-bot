from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
from typing import Any, Mapping
from urllib.parse import urlparse


ENDPOINT_TYPES = {
    "chainlog",
    "public_ops_status",
    "edgepower",
    "market_data",
    "generic",
}

TOKENISH_KEY_RE = re.compile(r"(^|_)(token|secret|password|webhook_url)$", re.IGNORECASE)
SECRET_HEADER_NAMES = {
    "authorization",
    "proxy-authorization",
    "x-api-key",
    "x-auth-token",
    "x-access-token",
    "api-key",
}
ENV_REF_RE = re.compile(r"\$\{([A-Z0-9_]+)\}")


class ConfigError(ValueError):
    """Raised when bot configuration is invalid or unsafe."""


@dataclass(frozen=True)
class EndpointConfig:
    name: str
    type: str
    url: str
    timeout_seconds: float = 10.0
    max_items: int = 25
    headers: Mapping[str, str] = field(default_factory=dict)

    def resolved_headers(self, env: Mapping[str, str] | None = None) -> dict[str, str]:
        return {
            str(key): resolve_env_template(str(value), env)
            for key, value in self.headers.items()
        }


@dataclass(frozen=True)
class ChannelConfig:
    name: str
    channel_id: str | None = None
    webhook_url_env: str | None = None
    mention_role_ids: tuple[str, ...] = ()

    def resolve_webhook_url(self, env: Mapping[str, str] | None = None) -> str | None:
        if not self.webhook_url_env:
            return None
        source = env or os.environ
        return source.get(self.webhook_url_env)


@dataclass(frozen=True)
class ScheduleConfig:
    name: str
    enabled: bool = False
    command: str = "brief"
    interval_minutes: int = 60
    channels: tuple[str, ...] = ()


@dataclass(frozen=True)
class BriefingConfig:
    title: str = "Operations Brief"
    timezone: str = "UTC"
    max_events: int = 8


@dataclass(frozen=True)
class BotConfig:
    discord_token_env: str = "DISCORD_BOT_TOKEN"
    application_id: str | None = None
    briefing: BriefingConfig = field(default_factory=BriefingConfig)
    endpoints: tuple[EndpointConfig, ...] = ()
    channels: tuple[ChannelConfig, ...] = ()
    schedules: tuple[ScheduleConfig, ...] = ()

    def get_channel(self, name: str) -> ChannelConfig:
        for channel in self.channels:
            if channel.name == name:
                return channel
        raise ConfigError(f"Unknown channel '{name}'")

    def resolve_bot_token(self, env: Mapping[str, str] | None = None) -> str | None:
        source = env or os.environ
        return source.get(self.discord_token_env)


def load_config(path: str | Path, env: Mapping[str, str] | None = None) -> BotConfig:
    config_path = Path(path)
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Config file not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Config file is not valid JSON: {exc}") from exc

    config = parse_config(data)
    validate_config(config, original=data, env=env)
    return config


def parse_config(data: Mapping[str, Any]) -> BotConfig:
    if not isinstance(data, Mapping):
        raise ConfigError("Config root must be a JSON object")

    discord = _as_mapping(data.get("discord", {}), "discord")
    briefing = _as_mapping(data.get("briefing", {}), "briefing")

    endpoints = tuple(_parse_endpoint(item, index) for index, item in enumerate(_as_list(data.get("endpoints", []), "endpoints")))
    channels = tuple(_parse_channel(item, index) for index, item in enumerate(_as_list(data.get("channels", []), "channels")))
    schedules = tuple(_parse_schedule(item, index) for index, item in enumerate(_as_list(data.get("schedules", []), "schedules")))

    return BotConfig(
        discord_token_env=str(discord.get("bot_token_env") or discord.get("discord_token_env") or "DISCORD_BOT_TOKEN"),
        application_id=_optional_str(discord.get("application_id")),
        briefing=BriefingConfig(
            title=str(briefing.get("title", "Operations Brief")),
            timezone=str(briefing.get("timezone", "UTC")),
            max_events=int(briefing.get("max_events", 8)),
        ),
        endpoints=endpoints,
        channels=channels,
        schedules=schedules,
    )


def validate_config(
    config: BotConfig,
    original: Mapping[str, Any] | None = None,
    env: Mapping[str, str] | None = None,
) -> None:
    if original is not None:
        _reject_inline_secrets(original)

    if not _is_env_name(config.discord_token_env):
        raise ConfigError("discord.bot_token_env must be an environment variable name")

    if config.briefing.max_events <= 0:
        raise ConfigError("briefing.max_events must be greater than zero")

    if not config.endpoints:
        raise ConfigError("At least one endpoint is required")

    endpoint_names: set[str] = set()
    for endpoint in config.endpoints:
        if not endpoint.name:
            raise ConfigError("Endpoint name cannot be empty")
        if endpoint.name in endpoint_names:
            raise ConfigError(f"Duplicate endpoint name: {endpoint.name}")
        endpoint_names.add(endpoint.name)
        if endpoint.type not in ENDPOINT_TYPES:
            raise ConfigError(f"Unsupported endpoint type '{endpoint.type}' for {endpoint.name}")
        _validate_http_url(endpoint.url, f"Endpoint '{endpoint.name}' url")
        if endpoint.timeout_seconds <= 0:
            raise ConfigError(f"Endpoint '{endpoint.name}' timeout_seconds must be positive")
        if endpoint.max_items <= 0:
            raise ConfigError(f"Endpoint '{endpoint.name}' max_items must be positive")
        endpoint.resolved_headers(env)

    channel_names: set[str] = set()
    for channel in config.channels:
        if not channel.name:
            raise ConfigError("Channel name cannot be empty")
        if channel.name in channel_names:
            raise ConfigError(f"Duplicate channel name: {channel.name}")
        channel_names.add(channel.name)
        if channel.webhook_url_env and not _is_env_name(channel.webhook_url_env):
            raise ConfigError(f"Channel '{channel.name}' webhook_url_env must be an environment variable name")
        if channel.channel_id and not channel.channel_id.isdigit():
            raise ConfigError(f"Channel '{channel.name}' channel_id must be a Discord snowflake string")
        for role_id in channel.mention_role_ids:
            if not role_id.isdigit():
                raise ConfigError(f"Channel '{channel.name}' mention role IDs must be Discord snowflake strings")

    for schedule in config.schedules:
        if schedule.interval_minutes <= 0:
            raise ConfigError(f"Schedule '{schedule.name}' interval_minutes must be positive")
        if schedule.command not in {"brief"}:
            raise ConfigError(f"Schedule '{schedule.name}' has unsupported command '{schedule.command}'")
        for channel_name in schedule.channels:
            if channel_name not in channel_names:
                raise ConfigError(f"Schedule '{schedule.name}' references unknown channel '{channel_name}'")


def resolve_env_template(value: str, env: Mapping[str, str] | None = None) -> str:
    source = env or os.environ

    def replace(match: re.Match[str]) -> str:
        env_name = match.group(1)
        if env_name not in source:
            raise ConfigError(f"Missing environment variable referenced by config: {env_name}")
        return source[env_name]

    return ENV_REF_RE.sub(replace, value)


def redact_url(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc or "unknown-host"
    path = parsed.path.rstrip("/")
    if not path:
        path = "/"
    return f"{parsed.scheme}://{host}{path}"


def _parse_endpoint(item: Any, index: int) -> EndpointConfig:
    mapping = _as_mapping(item, f"endpoints[{index}]")
    return EndpointConfig(
        name=str(mapping.get("name", "")).strip(),
        type=str(mapping.get("type", "generic")).strip(),
        url=str(mapping.get("url", "")).strip(),
        timeout_seconds=float(mapping.get("timeout_seconds", 10.0)),
        max_items=int(mapping.get("max_items", 25)),
        headers=dict(_as_mapping(mapping.get("headers", {}), f"endpoints[{index}].headers")),
    )


def _parse_channel(item: Any, index: int) -> ChannelConfig:
    mapping = _as_mapping(item, f"channels[{index}]")
    return ChannelConfig(
        name=str(mapping.get("name", "")).strip(),
        channel_id=_optional_str(mapping.get("channel_id")),
        webhook_url_env=_optional_str(mapping.get("webhook_url_env")),
        mention_role_ids=tuple(str(value) for value in mapping.get("mention_role_ids", [])),
    )


def _parse_schedule(item: Any, index: int) -> ScheduleConfig:
    mapping = _as_mapping(item, f"schedules[{index}]")
    return ScheduleConfig(
        name=str(mapping.get("name", f"schedule-{index}")).strip(),
        enabled=bool(mapping.get("enabled", False)),
        command=str(mapping.get("command", "brief")).strip(),
        interval_minutes=int(mapping.get("interval_minutes", 60)),
        channels=tuple(str(value) for value in mapping.get("channels", [])),
    )


def _reject_inline_secrets(value: Any, path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if key_text.lower() == "headers":
                _reject_inline_header_secrets(nested, nested_path)
                continue
            if _is_allowed_env_key(key_text):
                continue
            if TOKENISH_KEY_RE.search(key_text) and nested:
                raise ConfigError(f"Inline secret-like config value is not allowed at '{nested_path}'. Use an *_env field.")
            _reject_inline_secrets(nested, nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_inline_secrets(nested, f"{path}[{index}]")


def _validate_http_url(url: str, field: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConfigError(f"{field} must be an http or https URL")


def _is_allowed_env_key(key: str) -> bool:
    lowered = key.lower()
    return lowered.endswith("_env")


def _reject_inline_header_secrets(value: Any, path: str) -> None:
    if not isinstance(value, Mapping):
        raise ConfigError(f"{path} must be a JSON object")
    for key, nested in value.items():
        header_name = str(key).lower()
        if header_name in SECRET_HEADER_NAMES and nested:
            nested_text = str(nested)
            if "${" not in nested_text:
                raise ConfigError(f"Inline secret-like header value is not allowed at '{path}.{key}'. Use an environment reference.")


def _is_env_name(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Z_][A-Z0-9_]*", value))


def _as_mapping(value: Any, field_name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ConfigError(f"{field_name} must be a JSON object")
    return value


def _as_list(value: Any, field_name: str) -> list[Any]:
    if not isinstance(value, list):
        raise ConfigError(f"{field_name} must be a JSON array")
    return value


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
