import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import httpx

from services.weather import DWDForecastService


class GermanWeatherTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.service = DWDForecastService()
        self.service._cache.clear()
        self.addCleanup(self.service._cache.clear)

    async def test_warnings_use_wfs_axis_order_and_location_cache(self):
        warning = {"HEADLINE": "Amtliche WARNUNG vor DAUERREGEN"}
        response = httpx.Response(200, request=httpx.Request("GET", "https://maps.dwd.de"),
                                  json={"features": [{"properties": warning}]})
        with patch.object(httpx.AsyncClient, "get", return_value=response) as get:
            result = await self.service._fetch("warnings", 48.002, 12.637)
            self.assertEqual(result, [warning])
            params = get.call_args.kwargs["params"]
            self.assertIn("POINT(48.002 12.637)", params["CQL_FILTER"])
            await self.service._fetch("warnings", 48.002, 12.637)
            self.assertEqual(get.await_count, 1)
            await self.service._fetch("warnings", 52.52, 13.405)
            self.assertEqual(get.await_count, 2)

    async def test_spring_dst_and_freezing_point(self):
        start = int(datetime(2026, 3, 29, tzinfo=timezone.utc).timestamp())
        data = {
            "current": {"time": start, "temperature_2m": 0, "weather_code": 71},
            "daily": {"time": [start - 3600], "temperature_2m_max": [4],
                      "temperature_2m_min": [-5], "weather_code": [71],
                      "wind_speed_10m_max": [10], "precipitation_probability_max": [45]},
            "hourly": {"time": [start, start + 3600], "temperature_2m": [0, -2],
                       "weather_code": [71, 71], "precipitation_probability": [45, 50],
                       "precipitation": [0, 0], "is_day": [0, 0], "wind_speed_10m": [10, 10]},
        }
        self.service._fetch = AsyncMock(return_value=data)
        self.assertEqual((await self.service.get_current_observation())["temp_outdoor"], 32)
        self.assertEqual((await self.service.get_forecast_simple())[0]["low"], 23)
        hours = await self.service.get_hourly_forecast()
        self.assertEqual(hours[0]["start_time"], "2026-03-29T01:00:00+01:00")
        self.assertEqual(hours[1]["start_time"], "2026-03-29T03:00:00+02:00")
        self.assertEqual((await self.service.get_forecast())[0]["temperature"], 28.4)
