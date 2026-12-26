"""Read-only MQTT topic monitor and optional metric weather station."""
import asyncio
from collections import OrderedDict
from datetime import datetime, timezone
import json
import math
import ssl

import aiomqtt
from loguru import logger
from paho.mqtt.client import topic_matches_sub

from config import settings
from models.database import async_session
from models.weather import WeatherReading
from services.weather import WeatherService


def subscriptions():
    filters = list(dict.fromkeys(t.strip() for t in settings.mqtt_topics.split(",") if t.strip()))
    station = settings.mqtt_weather_topic.strip()
    if any(c in station for c in "+#\0"):
        raise ValueError("MQTT_WEATHER_TOPIC must be one exact topic.")
    for topic in filters:
        levels = topic.split("/")
        for i, level in enumerate(levels):
            if ("+" in level and level != "+") or ("#" in level and (level != "#" or i != len(levels) - 1)):
                raise ValueError("Invalid MQTT topic filter.")
    if station and not any(topic_matches_sub(t, station) for t in filters):
        filters.append(station)
    if not filters or any("\0" in t or len(t.encode()) > 65535 for t in filters):
        raise ValueError("Check MQTT_TOPICS and MQTT_WEATHER_TOPIC.")
    return filters


def weather_fields(payload):
    """Use Isaac's existing internal weather units. Never treat lifetime rain as today's rain."""
    data = json.loads(payload)
    if isinstance(data, dict) and isinstance(data.get("object"), dict):
        data = data["object"]  # ChirpStack decoded uplink
    if not isinstance(data, dict) or "temperature" not in data:
        raise ValueError("Missing temperature")

    fields = {}

    def add(key, column, low, high, convert=float):
        value = data.get(key)
        if value is None and key != "temperature":
            return
        if type(value) not in (int, float) or not low <= value <= high or not math.isfinite(value):
            raise ValueError(key)
        fields[column] = convert(value)

    def fahrenheit(c):
        return c * 1.8 + 32

    add("temperature", "temp_outdoor", -100, 80, fahrenheit)
    add("feels_like", "feels_like", -130, 130, fahrenheit)
    add("humidity", "humidity_outdoor", 0, 100, round)
    add("pressure", "pressure_relative", 300, 1200, lambda v: v / 33.8638866667)
    add("wind_speed_kmh", "wind_speed", 0, 500, lambda v: v / 1.609344)
    add("wind_gust_kmh", "wind_gust", 0, 500, lambda v: v / 1.609344)
    add("wind_direction", "wind_direction", 0, 360, round)
    add("rain_today_mm", "rain_daily", 0, 5000, lambda v: v / 25.4)
    add("rain_total_mm", "rain_total", 0, 1e9, lambda v: v / 25.4)
    add("rain_rate_mm_h", "rain_rate", 0, 5000, lambda v: v / 25.4)
    add("uv_index", "uv_index", 0, 50, round)
    add("solar_radiation", "solar_radiation", 0, 2500)
    add("soil_moisture", "soil_moisture_1", 0, 100, round)
    for i in range(1, 5):
        add(f"soil_moisture_{i}", f"soil_moisture_{i}", 0, 100, round)
    for i in range(1, 3):
        add(f"soil_temp_{i}", f"soil_temp_{i}", -100, 100, fahrenheit)
    return fields


class MQTTSubscriber:
    def __init__(self):
        self.state = "disabled"
        self.filters = []
        self.latest = OrderedDict()
        self.received = 0
        self.last_weather = None
        self.weather = WeatherService()

    def status(self):
        return {
            "state": self.state, "filters": self.filters, "received": self.received,
            "tls": settings.mqtt_tls, "weather_topic": settings.mqtt_weather_topic.strip(),
            "last_weather": self.last_weather, "topics": list(reversed(self.latest.values())),
        }

    async def receive(self, message):
        topic = str(message.topic)
        self.received += 1
        now = datetime.now(timezone.utc)
        payload = message.payload
        entry = {"topic": topic, "time": now, "retained": message.retain, "preview": ""}
        self.latest[topic] = entry
        self.latest.move_to_end(topic)
        if len(self.latest) > 32:
            self.latest.popitem(last=False)
        if not isinstance(payload, bytes) or len(payload) > 16384:
            entry["error"] = "Payload exceeds 16 KiB or is not bytes."
            return
        try:
            text = payload.decode()
        except UnicodeDecodeError:
            entry["error"] = "Expected UTF-8."
            return
        entry["preview"] = text[:512] + ("…" if len(text) > 512 else "")
        if topic != settings.mqtt_weather_topic.strip() or message.retain:
            return
        try:
            fields = weather_fields(text)
        except (ValueError, RecursionError):
            entry["error"] = "Invalid station JSON. Check temperature, units and numeric ranges."
            return
        async with async_session() as db:
            reading = WeatherReading(source="mqtt", reading_time=datetime.now(), **fields)
            db.add(reading)
            await db.commit()
            self.last_weather = now
            await self.weather.check_alerts(db, reading)

    async def run(self):
        if not settings.mqtt_host.strip():
            return
        try:
            self.filters = subscriptions()
        except ValueError as exc:
            self.state = "invalid configuration"
            logger.warning("MQTT: {}", exc)
            return
        delay = 2
        while True:
            self.state = "connecting"
            try:
                async with aiomqtt.Client(
                    settings.mqtt_host.strip(), settings.mqtt_port,
                    username=settings.mqtt_username or None, password=settings.mqtt_password or None,
                    tls_context=ssl.create_default_context() if settings.mqtt_tls else None,
                    timeout=10, max_queued_incoming_messages=100,
                ) as client:
                    granted = await client.subscribe([(t, 0) for t in self.filters])
                    if any(getattr(code, "value", code) >= 128 for code in granted):
                        raise aiomqtt.MqttError("Subscription denied")
                    self.state = "connected"
                    delay = 2
                    logger.info("MQTT subscriptions active")
                    async for message in client.messages:
                        try:
                            await self.receive(message)
                        except Exception as exc:
                            logger.warning("MQTT message processing failed ({})", type(exc).__name__)
            except Exception as exc:
                logger.warning("MQTT connection unavailable ({}), retrying in {}s", type(exc).__name__, delay)
            self.state = "retrying"
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
