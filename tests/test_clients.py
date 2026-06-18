import unittest

from discord_ops_brief_bot.clients import JsonEndpointClient, parse_endpoint_payload
from discord_ops_brief_bot.config import EndpointConfig


class ClientParsingTests(unittest.TestCase):
    def test_fetch_all_uses_mocked_fetcher_and_parses_chainlog(self):
        endpoint = EndpointConfig(name="chainlog", type="chainlog", url="https://chain.example.test")
        client = JsonEndpointClient(
            fetch_json=lambda _: {
                "entries": [
                    {
                        "title": "Deploy complete",
                        "severity": "notice",
                        "timestamp": "2026-06-18T12:00:00Z",
                    }
                ]
            }
        )
        result = client.fetch_endpoint(endpoint)

        self.assertTrue(result.ok)
        self.assertEqual(result.events[0].title, "Deploy complete")
        self.assertEqual(result.events[0].severity, "notice")

    def test_public_ops_status_components_become_warnings(self):
        endpoint = EndpointConfig(name="status", type="public_ops_status", url="https://status.example.test")
        events = parse_endpoint_payload(
            endpoint,
            {"components": [{"name": "API", "status": "degraded"}]},
        )

        self.assertEqual(events[0].severity, "warning")
        self.assertIn("API", events[0].title)

    def test_market_data_change_rules_are_deterministic(self):
        endpoint = EndpointConfig(name="market", type="market_data", url="https://market.example.test")
        events = parse_endpoint_payload(
            endpoint,
            {"symbols": [{"symbol": "EDGE", "price": 12.5, "change_percent": -11.2}]},
        )

        self.assertEqual(events[0].severity, "critical")
        self.assertIn("EDGE", events[0].title)


if __name__ == "__main__":
    unittest.main()

