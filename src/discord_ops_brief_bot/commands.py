from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .brief import build_brief, render_brief_markdown
from .clients import JsonEndpointClient
from .config import BotConfig, ConfigError, redact_url, validate_config


@dataclass(frozen=True)
class CommandContext:
    name: str
    subcommand: str | None = None
    options: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class CommandResponse:
    content: str
    ephemeral: bool = True


class CommandRouter:
    def __init__(self, config: BotConfig, client: JsonEndpointClient | None = None):
        self.config = config
        self.client = client or JsonEndpointClient()

    def route(self, command: str | Mapping[str, Any] | CommandContext) -> CommandResponse:
        context = parse_command(command)
        command_name = _canonical_command(context)
        if command_name == "brief":
            return self._brief()
        if command_name == "status":
            return self._status()
        if command_name == "endpoints":
            return self._endpoints()
        if command_name == "validate":
            return self._validate()
        return CommandResponse(
            content="Unknown command. Supported commands: /ops brief, /ops status, /ops endpoints, /ops validate.",
            ephemeral=True,
        )

    def _brief(self) -> CommandResponse:
        results = self.client.fetch_all(self.config.endpoints)
        brief = build_brief(
            results,
            title=self.config.briefing.title,
            max_events=self.config.briefing.max_events,
        )
        return CommandResponse(content=render_brief_markdown(brief), ephemeral=False)

    def _status(self) -> CommandResponse:
        results = self.client.fetch_all(self.config.endpoints)
        ok_count = sum(1 for result in results if result.ok)
        lines = [f"Endpoint collection: {ok_count}/{len(results)} ok"]
        for result in results:
            state = "ok" if result.ok else f"failed ({result.error or 'error'})"
            lines.append(f"- {result.endpoint.name}: {state}, {len(result.events)} event(s)")
        return CommandResponse(content="\n".join(lines), ephemeral=True)

    def _endpoints(self) -> CommandResponse:
        lines = ["Configured endpoints:"]
        for endpoint in self.config.endpoints:
            lines.append(f"- {endpoint.name} [{endpoint.type}] {redact_url(endpoint.url)}")
        return CommandResponse(content="\n".join(lines), ephemeral=True)

    def _validate(self) -> CommandResponse:
        try:
            validate_config(self.config)
        except ConfigError as exc:
            return CommandResponse(content=f"Configuration invalid: {exc}", ephemeral=True)
        return CommandResponse(content="Configuration valid. No inline Discord tokens or webhook URLs detected.", ephemeral=True)


def parse_command(command: str | Mapping[str, Any] | CommandContext) -> CommandContext:
    if isinstance(command, CommandContext):
        return command
    if isinstance(command, str):
        parts = command.strip().lstrip("/").split()
        if not parts:
            return CommandContext(name="")
        if len(parts) == 1:
            return CommandContext(name=parts[0])
        return CommandContext(name=parts[0], subcommand=parts[1])
    return _parse_interaction_mapping(command)


def _parse_interaction_mapping(command: Mapping[str, Any]) -> CommandContext:
    name = str(command.get("name", ""))
    options = command.get("options") or []
    if isinstance(options, list) and options:
        first = options[0]
        if isinstance(first, Mapping) and "name" in first:
            return CommandContext(name=name, subcommand=str(first["name"]), options=first)
    return CommandContext(name=name, options=command)


def _canonical_command(context: CommandContext) -> str:
    if context.name == "ops" and context.subcommand:
        return context.subcommand
    return context.name

