from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Callable, Mapping
from urllib.request import Request, urlopen


DISCORD_API_BASE = "https://discord.com/api/v10"
MAX_CONTENT_LENGTH = 2000


@dataclass(frozen=True)
class DiscordResponse:
    status_code: int
    body: str


HttpPoster = Callable[[str, Mapping[str, str], Mapping[str, Any]], DiscordResponse]


def build_message_payload(
    content: str,
    role_ids: tuple[str, ...] = (),
    username: str | None = "Ops Brief Bot",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "content": truncate_discord_content(content),
        "allowed_mentions": {
            "parse": [],
            "roles": list(role_ids),
        },
    }
    if username:
        payload["username"] = username
    return payload


def build_bot_channel_message_payload(content: str, role_ids: tuple[str, ...] = ()) -> dict[str, Any]:
    payload = build_message_payload(content, role_ids=role_ids, username=None)
    payload.pop("username", None)
    return payload


def truncate_discord_content(content: str) -> str:
    if len(content) <= MAX_CONTENT_LENGTH:
        return content
    suffix = "\n...[truncated]"
    return f"{content[: MAX_CONTENT_LENGTH - len(suffix)].rstrip()}{suffix}"


class DiscordPoster:
    def __init__(self, http_post: HttpPoster | None = None):
        self._http_post = http_post or post_json_via_urllib

    def post_webhook(self, webhook_url: str, payload: Mapping[str, Any]) -> DiscordResponse:
        if not webhook_url.startswith("https://discord.com/api/webhooks/"):
            raise ValueError("webhook_url must be an official Discord webhook API URL")
        return self._http_post(webhook_url, {"Content-Type": "application/json"}, payload)

    def post_bot_channel_message(self, bot_token: str, channel_id: str, payload: Mapping[str, Any]) -> DiscordResponse:
        if not channel_id.isdigit():
            raise ValueError("channel_id must be a Discord snowflake string")
        url = f"{DISCORD_API_BASE}/channels/{channel_id}/messages"
        headers = {
            "Authorization": f"Bot {bot_token}",
            "Content-Type": "application/json",
        }
        return self._http_post(url, headers, payload)


def post_json_via_urllib(url: str, headers: Mapping[str, str], payload: Mapping[str, Any]) -> DiscordResponse:
    body = json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, headers=dict(headers), method="POST")
    with urlopen(request, timeout=15) as response:  # nosec B310 - Discord API URLs are validated by caller
        response_body = response.read().decode("utf-8", errors="replace")
        return DiscordResponse(status_code=response.status, body=response_body)

