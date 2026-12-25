from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

import ntfy_client


class NtfyTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = self.enterContext(patch.object(ntfy_client, "settings"))
        self.settings.is_dev_instance = False
        self.settings.ntfy_topic = "test-topic"
        self.settings.ntfy_server = "https://push.example/"
        self.settings.ntfy_token = "test-token"
        self.post = self.enterContext(patch.object(httpx.AsyncClient, "post", autospec=True))

    async def test_publish(self):
        self.post.return_value = httpx.Response(200, request=httpx.Request("POST", "https://push.example/"))
        self.assertTrue(await ntfy_client.publish("Isaac", "Gießen"))
        args, kwargs = self.post.call_args
        self.assertEqual(args[1], "https://push.example/")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-token")
        self.assertEqual(kwargs["json"], {"topic": "test-topic", "title": "Isaac", "message": "Gießen"})

    async def test_disabled(self):
        self.settings.ntfy_topic = ""
        self.assertFalse(await ntfy_client.publish("Isaac", "Test"))
        self.settings.ntfy_topic = "test"
        self.settings.is_dev_instance = True
        self.assertFalse(await ntfy_client.publish("Isaac", "Test"))
        self.post.assert_not_called()

    async def test_explicit_test_on_dev(self):
        self.settings.is_dev_instance = True
        self.post.return_value = httpx.Response(403, request=httpx.Request("POST", "https://push.example/"))
        self.assertFalse(await ntfy_client.publish("Isaac", "Test", manual_test=True))
        self.post.assert_awaited_once()

    async def test_timeout_without_token(self):
        self.settings.ntfy_token = ""
        self.post.side_effect = httpx.ReadTimeout("timeout")
        self.assertFalse(await ntfy_client.publish("Isaac", "Test"))
        self.assertEqual(self.post.call_args.kwargs["headers"], {})
