import json
import tempfile
import unittest
from pathlib import Path

from discord_ops_brief_bot.config import ConfigError, load_config, parse_config, redact_url, validate_config


class ConfigTests(unittest.TestCase):
    def test_loads_valid_config_and_resolves_env_headers(self):
        data = {
            "discord": {"bot_token_env": "DISCORD_BOT_TOKEN"},
            "briefing": {"title": "Ops", "max_events": 3},
            "endpoints": [
                {
                    "name": "edge",
                    "type": "edgepower",
                    "url": "https://edge.example.test/api",
                    "headers": {"Authorization": "Bearer ${EDGE_TOKEN}"},
                }
            ],
            "channels": [{"name": "ops", "channel_id": "1234567890", "webhook_url_env": "DISCORD_WEBHOOK"}],
            "schedules": [{"name": "hourly", "enabled": False, "interval_minutes": 60, "channels": ["ops"]}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            config = load_config(path, env={"EDGE_TOKEN": "secret"})

        self.assertEqual(config.briefing.title, "Ops")
        self.assertEqual(config.endpoints[0].resolved_headers({"EDGE_TOKEN": "secret"})["Authorization"], "Bearer secret")

    def test_rejects_inline_bot_token(self):
        data = {
            "discord": {"bot_token": "not-allowed"},
            "endpoints": [{"name": "status", "type": "generic", "url": "https://status.example.test"}],
        }
        config = parse_config(data)
        with self.assertRaises(ConfigError):
            validate_config(config, original=data)

    def test_redact_url_removes_query(self):
        self.assertEqual(
            redact_url("https://example.test/path/events?token=secret"),
            "https://example.test/path/events",
        )


if __name__ == "__main__":
    unittest.main()

