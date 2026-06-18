from datetime import datetime, timezone
import unittest

from discord_ops_brief_bot.brief import build_brief, render_brief_markdown
from discord_ops_brief_bot.clients import EndpointResult
from discord_ops_brief_bot.config import EndpointConfig
from discord_ops_brief_bot.events import OpsEvent


class BriefBuilderTests(unittest.TestCase):
    def test_builds_sorted_deterministic_brief(self):
        endpoint = EndpointConfig(name="status", type="generic", url="https://status.example.test")
        results = [
            EndpointResult(
                endpoint=endpoint,
                ok=True,
                events=(
                    OpsEvent(source="status", title="Minor change", severity="notice"),
                    OpsEvent(source="status", title="API down", severity="critical"),
                ),
            )
        ]

        brief = build_brief(results, title="Ops", now=datetime(2026, 6, 18, tzinfo=timezone.utc))
        rendered = render_brief_markdown(brief)

        self.assertEqual(brief.risk_level, "critical")
        self.assertLess(rendered.index("API down"), rendered.index("Minor change"))
        self.assertIn("Generated: 2026-06-18 00:00 UTC", rendered)

    def test_failed_endpoint_becomes_collection_warning(self):
        endpoint = EndpointConfig(name="edge", type="generic", url="https://edge.example.test")
        brief = build_brief([EndpointResult(endpoint=endpoint, ok=False, error="HTTP 500")])

        self.assertEqual(brief.risk_level, "warning")
        self.assertIn("Collection Warnings", [section.title for section in brief.sections])


if __name__ == "__main__":
    unittest.main()

