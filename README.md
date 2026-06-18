# Discord Ops Brief Bot

`discord-ops-brief-bot` is a small, official Discord bot/webhook project for operations briefings. It fetches configured JSON endpoints such as Chainlog, Public Ops Status, EdgePower, and market-data feeds, summarizes recent events with deterministic local rules, and can post scheduled briefings to configured Discord channels through official bot or webhook APIs.

It does not use selfbots, user tokens, DM scraping, browser automation, or token-printing workflows.

## Features

- Slash-command style handlers that can be tested locally without Discord.
- JSON endpoint clients with parsers for Chainlog, Public Ops Status, EdgePower, market-data, and generic event feeds.
- Deterministic brief generation: no remote LLM calls and no nondeterministic ranking.
- Official Discord delivery only:
  - Webhook URL from an environment variable.
  - Bot token from an environment variable and Discord's channel message API.
- CLI commands for validation, local brief preview, one-shot delivery, and a scheduler loop.
- Standard-library runtime with unit tests that do not perform live network calls.

## Install

From this project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m unittest discover -s tests
```

You can also run the package without installation:

```powershell
python -m discord_ops_brief_bot --help
```

## Discord Bot Token Setup

1. Open the [Discord Developer Portal](https://discord.com/developers/applications).
2. Create or select an application.
3. Add a bot user under **Bot**.
4. Copy the bot token once and store it in an environment variable:

```powershell
$env:DISCORD_BOT_TOKEN = "redacted-real-token"
```

5. Invite the bot with official OAuth2 scopes:
   - `bot`
   - `applications.commands`

6. Grant the minimum channel permission needed for delivery:
   - `Send Messages`

For webhook posting, create a Discord channel webhook and store its URL in an environment variable:

```powershell
$env:DISCORD_OPS_WEBHOOK_URL = "https://discord.com/api/webhooks/redacted"
```

Do not place bot tokens or webhook URLs directly in `config.json`. Use `*_env` fields.

## Configuration

Start from the example:

```powershell
Copy-Item .\config.example.json .\config.json
```

Important fields:

- `discord.bot_token_env`: environment variable name containing the bot token.
- `channels[].channel_id`: Discord channel ID for bot-token delivery.
- `channels[].webhook_url_env`: environment variable name containing the official Discord webhook URL.
- `channels[].mention_role_ids`: role IDs allowed in `allowed_mentions`.
- `endpoints[]`: JSON feeds to fetch and parse.
- `schedules[]`: optional recurring posting loops.

Validate before sending:

```powershell
discord-ops-brief-bot validate --config .\config.json
```

## Endpoint Types

Supported endpoint `type` values:

- `chainlog`: parses `entries`, `events`, `changes`, or a list root.
- `public_ops_status`: parses `incidents`, `components`, `status`, or generic status fields.
- `edgepower`: parses `alerts`, `jobs`, `tasks`, `nodes`, or `workers`.
- `market_data`: parses `alerts`, `markets`, `symbols`, or `assets`.
- `generic`: parses `events`, `items`, `results`, `data`, or a list root.

Endpoint headers may reference environment variables with `${NAME}`:

```json
{
  "headers": {
    "Authorization": "Bearer ${EDGEPOWER_API_TOKEN}"
  }
}
```

## Slash Commands

The command router exposes slash-command style handlers locally. These are designed to be wired to Discord Interactions by an HTTP adapter or gateway process, but they are testable without Discord.

Local command examples:

```powershell
discord-ops-brief-bot brief --config .\config.json
discord-ops-brief-bot validate --config .\config.json
```

Router command names:

- `/ops brief`: fetch endpoints and render the current briefing.
- `/ops status`: fetch endpoints and return collection health.
- `/ops endpoints`: list configured endpoints with redacted URLs.
- `/ops validate`: validate configuration and safety boundaries.

Suggested Discord slash command shape:

```json
{
  "name": "ops",
  "description": "Operations briefing tools",
  "options": [
    { "name": "brief", "type": 1, "description": "Render the current operations brief" },
    { "name": "status", "type": 1, "description": "Check configured endpoint collection health" },
    { "name": "endpoints", "type": 1, "description": "List configured endpoint names and hosts" },
    { "name": "validate", "type": 1, "description": "Validate bot configuration" }
  ]
}
```

## Delivery

Preview without sending:

```powershell
discord-ops-brief-bot brief --config .\config.json
discord-ops-brief-bot send-once --config .\config.json --channel ops --dry-run
```

Send once:

```powershell
discord-ops-brief-bot send-once --config .\config.json --channel ops
```

Start the scheduler loop:

```powershell
discord-ops-brief-bot scheduler --config .\config.json
```

Delivery order per channel:

1. Use `webhook_url_env` if present and the environment variable is set.
2. Otherwise use `channel_id` with the bot token from `discord.bot_token_env`.

## Deployment Notes

- Run as a normal service, scheduled task, container, or process supervisor.
- Keep `config.json` and environment variables outside source control.
- Prefer webhook delivery for narrow channel posting and bot-token delivery when you also need official slash-command registration or broader bot capabilities.
- Configure endpoint timeouts conservatively. A failed endpoint is included as a collection warning rather than blocking the whole brief.
- Rotate Discord tokens and webhook URLs if they are ever exposed.

## Safety Boundaries

This project is intentionally limited to official, allowed Discord automation:

- Uses bot tokens only through Discord's official bot API.
- Uses channel webhooks only through official webhook URLs.
- Never accepts or stores user tokens.
- Never automates a user account.
- Never scrapes DMs or private user content.
- Never prints configured secrets in validation, errors, or brief output.
- Does not execute endpoint-provided commands or perform money movement.

