from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from fastapi import HTTPException
import httpx

from services import permapeople as api
from routers.plants import PlantCreate
from routers.seeds import SeedCreate


class PermapeopleTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(api.settings, "permapeople_key_id", "client"))
        self.enterContext(patch.object(api.settings, "permapeople_key_secret", "test-token"))
        self.get = self.enterContext(patch.object(httpx.AsyncClient, "get", autospec=True))

    def reply(self, body, status=200):
        self.get.return_value = httpx.Response(status, json=body, request=httpx.Request("GET", api.BASE))

    async def test_preview(self):
        self.reply({"plants": [None, {"id": 42, "name": "Tomato", "scientific_name": "Solanum lycopersicum",
            "link": "/plants/example", "data": [
                {"key": "German name", "value": "Tomate"},
                {"key": "Water requirement", "value": "Moist"},
                {"key": "Light requirement", "value": "Full sun"},
                {"key": "Germination temperature", "value": "70-80°F"},
                {"key": "Propagation - Transplanting", "value": "5 weeks before last frost"},
                {"key": "Days to germination", "value": "5-10 days"},
                {"key": "Frost sensitive", "value": "No"},
                {"key": "Unknown", "value": "ignored"},
            ]}]})
        result, = await api.lookup(seed=True, q=" Tomato ")
        args, kwargs = self.get.await_args
        self.assertEqual(args[1], "https://permapeople.org/api/search")
        self.assertEqual(kwargs["params"], {"q": "Tomato", "per_page": 12})
        self.assertEqual(kwargs["headers"]["x-permapeople-key-secret"], "test-token")
        self.assertNotIn("test-token", str(result))
        self.assertEqual(result["url"], "https://permapeople.org/plants/example")
        seed = SeedCreate(**result["fields"])
        self.assertFalse(seed.frost_sensitive)
        self.assertEqual(seed.name, "Tomate")
        self.assertEqual(seed.optimal_germ_temp, "21.1–26.7 °C")
        self.assertEqual(seed.days_to_germination, "5-10 days")
        self.assertEqual(seed.indoor_start, "5 weeks before last frost")
        self.assertEqual(seed.water_requirement.value, "moderate")
        plant, = await api.lookup(seed=False, q="Tomate")
        self.assertEqual(PlantCreate(**plant["fields"]).moisture_preference.value, "moist")
        self.assertNotIn("water_schedule", plant["fields"])

    async def test_companions_and_sparse_results(self):
        self.reply({"plants": [{"id": 18, "name": "Basil", "link": "//invalid.example", "data": None}]})
        item, = await api.lookup(seed=True, companions=42)
        self.assertEqual(self.get.await_args.args[1], "https://permapeople.org/api/plants/42/companions")
        self.assertEqual(item["fields"], {"name": "Basil"})
        self.assertEqual(item["url"], "https://permapeople.org/plants/18")

    async def test_disabled(self):
        with patch.object(api.settings, "permapeople_key_secret", ""), self.assertRaises(HTTPException) as error:
            await api.lookup(seed=True, q="Tomato")
        self.assertEqual(error.exception.status_code, 503)
        self.get.assert_not_awaited()

    async def test_provider_errors(self):
        for status in (200, 401, 403, 429, 503):
            self.reply({"error": "test-token"}, status)
            with self.assertRaises(HTTPException) as error:
                await api.lookup(seed=True, q="Tomato")
            self.assertEqual(error.exception.status_code, 429 if status == 429 else 502)
            self.assertNotIn("test-token", error.exception.detail)
