import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import aiomqtt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.weather import WeatherReading
from services import mqtt


def message(payload, topic="garden/weather", retained=False):
    return SimpleNamespace(topic=topic, payload=payload, retain=retained)


class MQTTTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.multiple(mqtt.settings, mqtt_host="broker", mqtt_password="secret",
                                         mqtt_topics="garden/#", mqtt_weather_topic="garden/weather",
                                         mqtt_weather_max_age_minutes=30))
        self.sub = mqtt.MQTTSubscriber()

    async def test_disabled_and_invalid_config(self):
        with patch.object(aiomqtt, "Client") as client:
            with patch.object(mqtt.settings, "mqtt_host", ""):
                await self.sub.run()
                self.assertEqual(self.sub.state, "disabled")
            with patch.object(mqtt.settings, "mqtt_weather_topic", "garden/+"):
                await self.sub.run()
                self.assertEqual(self.sub.state, "invalid configuration")
            client.assert_not_called()
        self.assertNotIn("secret", str(self.sub.status()))

    def test_subscriptions(self):
        self.assertEqual(mqtt.subscriptions(), ["garden/#"])
        with patch.object(mqtt.settings, "mqtt_topics", "house/+, house/+, sensors/#"):
            self.assertEqual(mqtt.subscriptions(), ["house/+", "sensors/#", "garden/weather"])
        with patch.object(mqtt.settings, "mqtt_topics", "house/#/bad"):
            with self.assertRaises(ValueError):
                mqtt.subscriptions()

    async def test_monitor_only(self):
        with patch.object(mqtt, "async_session") as session:
            await self.sub.receive(message(b'{"temperature":0}', retained=True))
            for invalid in [b"bad", b"[]", b'{"temperature":true}', b'{"temperature":NaN}',
                            b'{"temperature":17,"humidity":105}', b"\xff", b"x" * 17000]:
                await self.sub.receive(message(invalid))
                self.assertIn("error", self.sub.status()["topics"][0])
            for i in range(40):
                await self.sub.receive(message(str(i).encode(), f"garden/bed/{i}"))
            session.assert_not_called()
        self.assertEqual(len(self.sub.latest), 32)
        self.assertEqual(self.sub.status()["topics"][0]["preview"], "39")

    async def test_metric_station_and_stale_fallback(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as conn:
            await conn.run_sync(WeatherReading.__table__.create)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        with patch.object(mqtt, "async_session", sessions), patch.object(self.sub.weather, "check_alerts") as alerts:
            await self.sub.receive(message(b'{"object":{"temperature":0,"humidity":0,"wind_speed_kmh":16.09344,'
                                           b'"rain_today_mm":25.4,"rain_total_mm":254,"soil_moisture":42}}'))
            alerts.assert_awaited_once()
        async with sessions() as db:
            row = (await db.scalars(select(WeatherReading))).one()
            self.assertEqual((row.source, row.temp_outdoor, row.humidity_outdoor), ("mqtt", 32, 0))
            self.assertAlmostEqual(row.wind_speed, 10)
            self.assertEqual((row.rain_daily, row.rain_total, row.soil_moisture_1), (1, 10, 42))
            self.assertEqual(await self.sub.weather.get_latest_reading(db), row)
            row.received_at = datetime.utcnow() - timedelta(minutes=31)
            await db.commit()
            self.assertIsNone(await self.sub.weather.get_latest_reading(db))

    async def test_reconnect_after_disconnect(self):
        client = AsyncMock()
        client.__aenter__.side_effect = [aiomqtt.MqttError("offline"), asyncio.CancelledError()]
        with patch.object(aiomqtt, "Client", return_value=client), patch.object(asyncio, "sleep") as sleep:
            with self.assertRaises(asyncio.CancelledError):
                await self.sub.run()
        sleep.assert_awaited_once_with(2)
        self.assertEqual(client.__aenter__.await_count, 2)
