import unittest

from discord_ops_brief_bot.clients import EndpointResult, JsonEndpointClient
from discord_ops_brief_bot.commands import CommandRouter
from discord_ops_brief_bot.config import BotConfig, BriefingConfig, EndpointConfig
from discord_ops_brief_bot.events import OpsEvent


class CommandRouterTests(unittest.TestCase):
    def test_routes_local_slash_style_brief(self):
        endpoint = EndpointConfig(name="status", type="generic", url="https://status.example.test")
        config = BotConfig(briefing=BriefingConfig(title="Ops"), endpoints=(endpoint,))
        client = JsonEndpointClient(fetch_json=lambda _: [{"title": "All good", "severity": "info"}])
        response = CommandRouter(config, client=client).route("/ops brief")

        self.assertFalse(response.ephemeral)
        self.assertIn("Ops", response.content)
        self.assertIn("All good", response.content)

    def test_routes_discord_interaction_mapping(self):
        endpoint = EndpointConfig(name="status", type="generic", url="https://status.example.test")
        config = BotConfig(endpoints=(endpoint,))
        client = JsonEndpointClient(
            fetch_json=lambda _: {"events": [{"title": "API degraded", "severity": "warning"}]}
        )
        response = CommandRouter(config, client=client).route(
            {"name": "ops", "options": [{"name": "status", "type": 1}]}
        )

        self.assertTrue(response.ephemeral)
        self.assertIn("1/1 ok", response.content)

    def test_endpoints_command_redacts_query(self):
        endpoint = EndpointConfig(
            name="market",
            type="market_data",
            url="https://market.example.test/snapshot?token=secret",
        )
        config = BotConfig(endpoints=(endpoint,))
        response = CommandRouter(config).route("/ops endpoints")

        self.assertIn("https://market.example.test/snapshot", response.content)
        self.assertNotIn("secret", response.content)


if __name__ == "__main__":
    unittest.main()

