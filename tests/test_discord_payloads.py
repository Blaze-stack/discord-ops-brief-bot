import unittest

from discord_ops_brief_bot.discord_payloads import (
    DiscordPoster,
    DiscordResponse,
    build_bot_channel_message_payload,
    build_message_payload,
)


class DiscordPayloadTests(unittest.TestCase):
    def test_payload_uses_allowed_mentions_roles_only(self):
        payload = build_message_payload("hello <@&123>", role_ids=("123",))

        self.assertEqual(payload["allowed_mentions"]["parse"], [])
        self.assertEqual(payload["allowed_mentions"]["roles"], ["123"])
        self.assertEqual(payload["username"], "Ops Brief Bot")

    def test_bot_payload_has_no_webhook_username(self):
        payload = build_bot_channel_message_payload("hello", role_ids=())

        self.assertNotIn("username", payload)
        self.assertEqual(payload["content"], "hello")

    def test_poster_uses_official_webhook_url(self):
        calls = []

        def fake_post(url, headers, payload):
            calls.append((url, headers, payload))
            return DiscordResponse(status_code=204, body="")

        poster = DiscordPoster(http_post=fake_post)
        response = poster.post_webhook("https://discord.com/api/webhooks/123/abc", {"content": "ok"})

        self.assertEqual(response.status_code, 204)
        self.assertEqual(calls[0][0], "https://discord.com/api/webhooks/123/abc")

    def test_rejects_non_discord_webhook_url(self):
        poster = DiscordPoster(http_post=lambda *_: DiscordResponse(status_code=204, body=""))

        with self.assertRaises(ValueError):
            poster.post_webhook("https://example.test/webhook", {"content": "no"})


if __name__ == "__main__":
    unittest.main()

