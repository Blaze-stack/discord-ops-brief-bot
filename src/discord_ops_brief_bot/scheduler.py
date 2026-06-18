from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Mapping

from .brief import build_brief, render_brief_markdown
from .clients import JsonEndpointClient
from .config import BotConfig, ChannelConfig, ConfigError
from .discord_payloads import DiscordPoster, DiscordResponse, build_bot_channel_message_payload, build_message_payload


@dataclass(frozen=True)
class SendResult:
    channel_name: str
    method: str
    status_code: int | None
    dry_run: bool = False


def build_current_brief(config: BotConfig, client: JsonEndpointClient | None = None) -> str:
    endpoint_client = client or JsonEndpointClient()
    results = endpoint_client.fetch_all(config.endpoints)
    brief = build_brief(
        results,
        title=config.briefing.title,
        max_events=config.briefing.max_events,
    )
    return render_brief_markdown(brief)


def send_brief_once(
    config: BotConfig,
    channel_names: tuple[str, ...] | None = None,
    client: JsonEndpointClient | None = None,
    poster: DiscordPoster | None = None,
    env: Mapping[str, str] | None = None,
    dry_run: bool = False,
) -> tuple[SendResult, ...]:
    content = build_current_brief(config, client=client)
    selected_channels = _select_channels(config, channel_names)
    discord_poster = poster or DiscordPoster()
    results: list[SendResult] = []
    for channel in selected_channels:
        results.append(_send_channel(config, channel, content, discord_poster, env=env, dry_run=dry_run))
    return tuple(results)


def run_scheduler(
    config: BotConfig,
    client: JsonEndpointClient | None = None,
    poster: DiscordPoster | None = None,
    env: Mapping[str, str] | None = None,
    sleep_seconds: float = 5.0,
) -> None:
    due_at = {
        schedule.name: 0.0
        for schedule in config.schedules
        if schedule.enabled
    }
    if not due_at:
        raise ConfigError("No enabled schedules configured")
    while True:
        now = time.monotonic()
        for schedule in config.schedules:
            if not schedule.enabled:
                continue
            if now >= due_at[schedule.name]:
                send_brief_once(
                    config,
                    channel_names=schedule.channels,
                    client=client,
                    poster=poster,
                    env=env,
                    dry_run=False,
                )
                due_at[schedule.name] = now + (schedule.interval_minutes * 60)
        time.sleep(sleep_seconds)


def _select_channels(config: BotConfig, channel_names: tuple[str, ...] | None) -> tuple[ChannelConfig, ...]:
    if channel_names:
        return tuple(config.get_channel(name) for name in channel_names)
    if not config.channels:
        raise ConfigError("No channels configured")
    return config.channels


def _send_channel(
    config: BotConfig,
    channel: ChannelConfig,
    content: str,
    poster: DiscordPoster,
    env: Mapping[str, str] | None,
    dry_run: bool,
) -> SendResult:
    webhook_url = channel.resolve_webhook_url(env)
    if webhook_url:
        payload = build_message_payload(content, role_ids=channel.mention_role_ids)
        if dry_run:
            return SendResult(channel_name=channel.name, method="webhook", status_code=None, dry_run=True)
        response = poster.post_webhook(webhook_url, payload)
        return _result(channel, "webhook", response)

    bot_token = config.resolve_bot_token(env)
    if bot_token and channel.channel_id:
        payload = build_bot_channel_message_payload(content, role_ids=channel.mention_role_ids)
        if dry_run:
            return SendResult(channel_name=channel.name, method="bot", status_code=None, dry_run=True)
        response = poster.post_bot_channel_message(bot_token, channel.channel_id, payload)
        return _result(channel, "bot", response)

    raise ConfigError(f"Channel '{channel.name}' has no resolved webhook URL or bot channel delivery credentials")


def _result(channel: ChannelConfig, method: str, response: DiscordResponse) -> SendResult:
    return SendResult(channel_name=channel.name, method=method, status_code=response.status_code, dry_run=False)

