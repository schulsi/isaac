"""
Weather Integration Service
- Ambient Weather Network for current conditions
- DWD ICON via Open-Meteo for forecasts

Settings are loaded from the database with fallback to config for backwards compatibility.
"""

import asyncio
import time
from itertools import groupby
from zoneinfo import ZoneInfo
from models.database import async_session
import httpx
import json
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List, Any, Tuple
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

import ntfy_client
from config import settings as config_settings
from models.weather import WeatherReading, WeatherAlert, AlertSeverity
from models.settings import AppSetting


BERLIN = ZoneInfo("Europe/Berlin")

# Default thresholds (mirrors routers/settings.py)
DEFAULT_THRESHOLDS = {
    "frost_warning_temp": 35.0,
    "freeze_warning_temp": 32.0,
    "heat_warning_temp": 95.0,
    "wind_warning_speed": 25.0,
    "rain_warning_inches": 2.0,
    "cold_protection_buffer": 7.0,
}


async def get_threshold(db: AsyncSession, key: str) -> float:
    """Get a threshold value from the database, or return default"""
    result = await db.execute(
        select(AppSetting).where(AppSetting.key == key)
    )
    setting = result.scalar_one_or_none()
    if setting and setting.value is not None:
        try:
            return float(setting.value)
        except ValueError:
            pass
    return DEFAULT_THRESHOLDS.get(key, 0.0)


async def get_location_from_db(db: AsyncSession) -> Tuple[Optional[float], Optional[float]]:
    """
    Get latitude and longitude from database settings.
    Returns (latitude, longitude) tuple, or (None, None) if not configured.
    Falls back to config file values for backwards compatibility.
    """
    lat_result = await db.execute(
        select(AppSetting).where(AppSetting.key == "latitude")
    )
    lon_result = await db.execute(
        select(AppSetting).where(AppSetting.key == "longitude")
    )

    lat_setting = lat_result.scalar_one_or_none()
    lon_setting = lon_result.scalar_one_or_none()

    lat = None
    lon = None

    # Try DB settings first
    if lat_setting and lat_setting.value:
        try:
            lat = float(lat_setting.value)
        except ValueError:
            pass

    if lon_setting and lon_setting.value:
        try:
            lon = float(lon_setting.value)
        except ValueError:
            pass

    # Fall back to config for backwards compatibility
    if lat is None and config_settings.latitude:
        lat = config_settings.latitude
    if lon is None and config_settings.longitude:
        lon = config_settings.longitude

    return lat, lon


async def get_awn_keys_from_db(db: AsyncSession) -> Tuple[Optional[str], Optional[str]]:
    """
    Get Ambient Weather API keys from database settings.
    Returns (api_key, app_key) tuple.
    Falls back to config file values for backwards compatibility.
    Uses get_setting which handles decryption of encrypted values.
    """
    from routers.settings import get_setting

    api_key = await get_setting(db, "awn_api_key")
    app_key = await get_setting(db, "awn_app_key")

    # Fall back to config for backwards compatibility
    if not api_key and config_settings.awn_api_key:
        api_key = config_settings.awn_api_key
    if not app_key and config_settings.awn_app_key:
        app_key = config_settings.awn_app_key

    return api_key, app_key


def condition(code):
    if code is None:
        return "Unknown"
    if code >= 95:
        return "Thunderstorm"
    if code in (85, 86) or 71 <= code <= 77:
        return "Snow"
    if code in (56, 57, 66, 67):
        return "Freezing rain"
    if code >= 80:
        return "Rain showers"
    if code >= 61:
        return "Rain"
    if code >= 51:
        return "Drizzle"
    if code >= 45:
        return "Fog"
    return {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy"}.get(code, "Unknown")


def fahrenheit(celsius):
    # The existing sensor data, alerts and plant thresholds use °F.
    return round(celsius * 1.8 + 32, 2)


class DWDForecastService:
    """DWD ICON via Open-Meteo and official DWD municipal warnings."""

    _cache = {}
    _locks = {"forecast": asyncio.Lock(), "warnings": asyncio.Lock()}

    async def _fetch(self, kind, lat=None, lon=None):
        if lat is None or lon is None:
            async with async_session() as db:
                lat, lon = await get_location_from_db(db)
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        if kind == "warnings":
            url = "https://maps.dwd.de/geoserver/dwd/ows"
            params = {
                "service": "WFS", "version": "2.0.0", "request": "GetFeature",
                "typeNames": "dwd:Warnungen_Gemeinden", "outputFormat": "application/json",
                "propertyName": "HEADLINE,DESCRIPTION,INSTRUCTION,ONSET,EXPIRES,SEVERITY,NAME",
                # WFS 2.0 uses EPSG:4326 latitude first for this DWD layer.
                "CQL_FILTER": f"INTERSECTS(THE_GEOM,POINT({float(lat)} {float(lon)}))",
            }
        else:
            url = "https://api.open-meteo.com/v1/dwd-icon"
            params = {
                "latitude": lat, "longitude": lon, "timezone": "Europe/Berlin",
                "timeformat": "unixtime", "forecast_days": 6,
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code",
                "hourly": "temperature_2m,weather_code,precipitation_probability,precipitation,is_day,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,wind_speed_10m_max,precipitation_probability_max",
            }
        async with self._locks[kind]:
            cached = self._cache.get(kind)
            if cached and cached[0] == (lat, lon) and cached[1] > time.monotonic():
                return cached[2]
            try:
                async with httpx.AsyncClient(timeout=20 if kind == "warnings" else 8) as client:
                    response = await client.get(url, params=params)
                    response.raise_for_status()
                    data = response.json()
                if kind == "warnings":
                    data = [item["properties"] for item in data["features"]]
                elif not all(data.get(k) for k in ("current", "daily", "hourly")):
                    raise ValueError("Incomplete forecast")
            except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
                logger.warning(f"DWD {kind} unavailable: {type(exc).__name__}")
                return None
            self._cache[kind] = ((lat, lon), time.monotonic() + 300, data)
            return data

    async def get_warnings(self):
        return await self._fetch("warnings")

    async def get_current_observation(self, lat=None, lon=None):
        data = await self._fetch("forecast", lat, lon)
        if not data:
            return None
        c, h = data["current"], data["hourly"]
        if c.get("temperature_2m") is None:
            return None
        wind = c.get("wind_direction_10m")
        rain = [v for t, v in zip(h["time"], h["precipitation"])
                if data["daily"]["time"][0] < t <= c["time"] and v is not None]
        return {
            "source": "dwd-icon", "timestamp": datetime.fromtimestamp(c["time"], timezone.utc).isoformat(),
            "temp_outdoor": fahrenheit(c["temperature_2m"]),
            "feels_like": fahrenheit(c["apparent_temperature"]) if c.get("apparent_temperature") is not None else None,
            "humidity_outdoor": c.get("relative_humidity_2m"),
            "wind_speed": c["wind_speed_10m"] / 1.609344 if c.get("wind_speed_10m") is not None else None,
            "wind_direction": ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[round(wind / 45) % 8] if wind is not None else None,
            "high": fahrenheit(data["daily"]["temperature_2m_max"][0]) if data["daily"]["temperature_2m_max"][0] is not None else None,
            "low": fahrenheit(data["daily"]["temperature_2m_min"][0]) if data["daily"]["temperature_2m_min"][0] is not None else None,
            "rain_today": sum(rain) / 25.4 if rain else None,
            "text_description": condition(c["weather_code"]),
        }

    async def get_forecast_simple(self, lat=None, lon=None):
        data = await self._fetch("forecast", lat, lon)
        if not data:
            return None
        d = data["daily"]
        days = []
        for i, stamp in enumerate(d["time"][:5]):
            date = datetime.fromtimestamp(stamp, BERLIN)
            high, low = d["temperature_2m_max"][i], d["temperature_2m_min"][i]
            wind = d["wind_speed_10m_max"][i]
            days.append({
                "name": date.strftime("%a"), "high": fahrenheit(high) if high is not None else None,
                "low": fahrenheit(low) if low is not None else None,
                "forecast": condition(d["weather_code"][i]), "icon": "",
                "wind": f"{wind:g} km/h" if wind is not None else "",
                "rain_chance": d["precipitation_probability_max"][i] or 0,
            })
        return days

    async def get_hourly_forecast(self, lat=None, lon=None):
        data = await self._fetch("forecast", lat, lon)
        if not data:
            return None
        h = data["hourly"]
        start = data["current"]["time"] // 3600 * 3600
        return [{
            "start_time": datetime.fromtimestamp(t, BERLIN).isoformat(),
            "temperature": fahrenheit(h["temperature_2m"][i]),
            "short_forecast": condition(h["weather_code"][i]),
            "rain_chance": h["precipitation_probability"][i] or 0,
            "is_daytime": bool(h["is_day"][i]),
            "wind_speed": h["wind_speed_10m"][i],
        } for i, t in enumerate(h["time"]) if t >= start and h["temperature_2m"][i] is not None][:48]

    async def get_forecast(self, lat=None, lon=None):
        # Cold protection needs the upcoming night's low, including after midnight.
        hourly = await self.get_hourly_forecast(lat, lon)
        periods = []
        for daytime, hours in groupby(hourly or [], key=lambda row: row["is_daytime"]):
            rows = list(hours)
            end = datetime.fromisoformat(rows[-1]["start_time"]) + timedelta(hours=1)
            periods.append({**rows[0], "end_time": end.isoformat(), "temperature_unit": "F",
                            "temperature": (max if daytime else min)(r["temperature"] for r in rows)})
        return periods

    async def get_rain_forecast(self, lat: float = None, lon: float = None) -> Dict[str, Any]:
        """
        Analyze hourly forecast to determine when rain is expected.
        Returns info about upcoming rain or clear conditions.
        Uses start_time from hourly periods for accurate time calculation.
        """
        hourly = await self.get_hourly_forecast(lat, lon)
        if not hourly:
            return {
                "has_data": False,
                "message": "Forecast unavailable"
            }

        # Use timezone-aware current time for accurate comparison
        now = datetime.now().astimezone()
        rain_keywords = ['rain', 'shower', 'storm', 'thunder', 'drizzle', 'precipitation']

        # Find first hour with rain in forecast text or high precipitation chance
        first_rain_entry = None
        for hour in hourly:
            forecast_lower = hour["short_forecast"].lower()
            has_rain_keyword = any(kw in forecast_lower for kw in rain_keywords)
            high_rain_chance = hour["rain_chance"] >= 40

            if has_rain_keyword or high_rain_chance:
                first_rain_entry = hour
                break

        if first_rain_entry is None:
            return {
                "has_data": True,
                "raining_now": False,
                "rain_expected": False,
                "hours_until_rain": None,
                "rain_chance": 0,
                "message": "No rain expected (48hr)"
            }

        # Calculate actual hours until rain using the period's start_time
        try:
            rain_start = datetime.fromisoformat(first_rain_entry["start_time"])
            diff = rain_start - now
            hours_until = max(0, int(diff.total_seconds() / 3600))
        except (ValueError, KeyError):
            # Fallback to index if start_time parsing fails
            hours_until = hourly.index(first_rain_entry)

        rain_hour = first_rain_entry

        if hours_until == 0:
            return {
                "has_data": True,
                "raining_now": True,
                "rain_expected": True,
                "hours_until_rain": 0,
                "rain_chance": rain_hour["rain_chance"],
                "forecast": rain_hour["short_forecast"],
                "message": f"Rain now ({rain_hour['rain_chance']}%)"
            }

        return {
            "has_data": True,
            "raining_now": False,
            "rain_expected": True,
            "hours_until_rain": hours_until,
            "rain_chance": rain_hour["rain_chance"],
            "forecast": rain_hour["short_forecast"],
            "message": f"Rain in {hours_until}hr ({rain_hour['rain_chance']}%)"
        }

class WeatherService:
    """Service for fetching and processing Ambient Weather data"""

    BASE_URL = "https://rt.ambientweather.net/v1"

    def __init__(self, api_key: str = None, app_key: str = None):
        """
        Initialize weather service.
        Keys can be passed directly or will fall back to config settings.
        For DB-based keys, use configure_from_db() method.
        """
        self.api_key = api_key or config_settings.awn_api_key
        self.app_key = app_key or config_settings.awn_app_key
        self._client: Optional[httpx.AsyncClient] = None

    async def configure_from_db(self, db: AsyncSession) -> None:
        """Load API keys from database settings"""
        api_key, app_key = await get_awn_keys_from_db(db)
        if api_key:
            self.api_key = api_key
        if app_key:
            self.app_key = app_key

    async def get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=30.0)
        return self._client

    async def close(self):
        if self._client:
            await self._client.aclose()

    async def fetch_current_weather(self) -> Optional[Dict[str, Any]]:
        """Fetch current weather from Ambient Weather API"""
        if config_settings.mqtt_weather_enabled:
            return None
        if not self.api_key or not self.app_key:
            logger.debug("Ambient Weather API keys not configured - using DWD forecast only")
            return None

        client = await self.get_client()
        url = f"{self.BASE_URL}/devices"
        params = {
            "apiKey": self.api_key,
            "applicationKey": self.app_key,
        }

        try:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            if data and len(data) > 0:
                # Get the most recent data from the first device
                device = data[0]
                if "lastData" in device:
                    return device["lastData"]

            logger.warning("No weather data returned from API")
            return None

        except httpx.HTTPStatusError as e:
            logger.error(f"Weather API HTTP error: {e.response.status_code} - {e.response.text[:200] if e.response.text else 'no body'}")
            return None
        except httpx.HTTPError as e:
            logger.error(f"Weather API error: {type(e).__name__} - {str(e) or 'timeout or connection error'}")
            return None

    def parse_reading(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Parse Ambient Weather API response into our format"""
        # Ambient Weather field mappings
        # See: https://github.com/ambient-weather/api-docs/wiki/Device-Data-Specs

        reading_time = datetime.fromtimestamp(data.get("dateutc", 0) / 1000)

        return {
            "reading_time": reading_time,
            "temp_outdoor": data.get("tempf"),
            "temp_indoor": data.get("tempinf"),
            "feels_like": data.get("feelsLike"),
            "dew_point": data.get("dewPoint"),
            "humidity_outdoor": data.get("humidity"),
            "humidity_indoor": data.get("humidityin"),
            "wind_speed": data.get("windspeedmph"),
            "wind_gust": data.get("windgustmph"),
            "wind_direction": data.get("winddir"),
            "wind_direction_avg": data.get("winddir_avg10m"),
            "pressure_relative": data.get("baromrelin"),
            "pressure_absolute": data.get("baromabsin"),
            "rain_hourly": data.get("hourlyrainin"),
            "rain_daily": data.get("dailyrainin"),
            "rain_weekly": data.get("weeklyrainin"),
            "rain_monthly": data.get("monthlyrainin"),
            "rain_total": data.get("totalrainin"),
            "rain_rate": data.get("rainratein"),
            "solar_radiation": data.get("solarradiation"),
            "uv_index": data.get("uv"),
            "battery_outdoor": data.get("battout"),
            # Soil moisture sensors (soilhum1-10 are percentage values)
            "soil_moisture_1": data.get("soilhum1"),
            "soil_moisture_2": data.get("soilhum2"),
            "soil_moisture_3": data.get("soilhum3"),
            "soil_moisture_4": data.get("soilhum4"),
            "soil_temp_1": data.get("soiltemp1f"),
            "soil_temp_2": data.get("soiltemp2f"),
            "raw_data": json.dumps(data),
        }

    async def save_reading(self, db: AsyncSession, data: Dict[str, Any]) -> WeatherReading:
        """Save a weather reading to the database"""
        parsed = self.parse_reading(data)
        reading = WeatherReading(**parsed)
        db.add(reading)
        await db.commit()
        await db.refresh(reading)
        logger.info(f"Saved weather reading at {reading.reading_time}")
        return reading

    async def get_latest_reading(self, db: AsyncSession) -> Optional[WeatherReading]:
        """Get the most recent weather reading from database"""
        query = select(WeatherReading)
        if config_settings.mqtt_weather_enabled:
            cutoff = datetime.utcnow() - timedelta(minutes=config_settings.mqtt_weather_max_age_minutes)
            query = query.where(WeatherReading.source == "mqtt", WeatherReading.received_at >= cutoff)
        else:
            query = query.where(WeatherReading.source.is_distinct_from("mqtt"))
        result = await db.execute(
            query.order_by(desc(WeatherReading.reading_time), desc(WeatherReading.id)).limit(1)
        )
        return result.scalar_one_or_none()

    async def get_readings_range(
        self, db: AsyncSession, start: datetime, end: datetime
    ) -> List[WeatherReading]:
        """Get weather readings within a time range"""
        result = await db.execute(
            select(WeatherReading)
            .where(WeatherReading.reading_time >= start)
            .where(WeatherReading.reading_time <= end)
            .order_by(desc(WeatherReading.reading_time))
        )
        return result.scalars().all()

    async def check_alerts(
        self, db: AsyncSession, reading: WeatherReading
    ) -> List[WeatherAlert]:
        """Check weather conditions and generate alerts if needed"""
        alerts = []

        # Get dynamic thresholds from settings
        frost_temp = await get_threshold(db, "frost_warning_temp")
        freeze_temp = await get_threshold(db, "freeze_warning_temp")
        heat_temp = await get_threshold(db, "heat_warning_temp")
        wind_speed = await get_threshold(db, "wind_warning_speed")
        rain_inches = await get_threshold(db, "rain_warning_inches")

        # Frost warning
        if reading.temp_outdoor is not None and reading.temp_outdoor <= frost_temp:
            severity = (
                AlertSeverity.CRITICAL
                if reading.temp_outdoor <= freeze_temp
                else AlertSeverity.WARNING
            )
            alert_type = (
                "freeze_warning"
                if reading.temp_outdoor <= freeze_temp
                else "frost_warning"
            )

            alert = WeatherAlert(
                alert_type=alert_type,
                severity=severity,
                title=f"{'Freeze' if severity == AlertSeverity.CRITICAL else 'Frost'} Warning",
                message=f"Temperature has dropped to {(reading.temp_outdoor - 32) / 1.8:.1f} °C. "
                f"Protect frost-sensitive plants!",
                trigger_value=reading.temp_outdoor,
                threshold_value=frost_temp,
                recommended_actions="Cover frost-sensitive plants with blankets or frost cloth. "
                "Move potted plants indoors. Check on citrus trees.",
                expires_at=datetime.utcnow() + timedelta(hours=12),
            )
            alerts.append(alert)

        # Heat warning
        if reading.temp_outdoor and reading.temp_outdoor >= heat_temp:
            alert = WeatherAlert(
                alert_type="heat_warning",
                severity=AlertSeverity.WARNING,
                title="Extreme Heat Warning",
                message=f"Temperature has reached {(reading.temp_outdoor - 32) / 1.8:.1f} °C. "
                f"Ensure animals have shade and water.",
                trigger_value=reading.temp_outdoor,
                threshold_value=heat_temp,
                recommended_actions="Ensure all animals have access to shade and fresh water. "
                "Consider additional watering for plants. Avoid working during peak heat.",
                expires_at=datetime.utcnow() + timedelta(hours=8),
            )
            alerts.append(alert)

        # High wind warning
        if reading.wind_gust and reading.wind_gust >= wind_speed:
            alert = WeatherAlert(
                alert_type="wind_warning",
                severity=AlertSeverity.WARNING,
                title="High Wind Warning",
                message=f"Wind gusts reaching {reading.wind_gust * 1.609344:.1f} km/h.",
                trigger_value=reading.wind_gust,
                threshold_value=wind_speed,
                recommended_actions="Secure loose items. Check that animal shelters are stable. "
                "Young trees may need staking.",
                expires_at=datetime.utcnow() + timedelta(hours=6),
            )
            alerts.append(alert)

        # Heavy rain warning
        if reading.rain_daily and reading.rain_daily >= rain_inches:
            alert = WeatherAlert(
                alert_type="heavy_rain",
                severity=AlertSeverity.INFO,
                title="Heavy Rain",
                message=f"Daily rainfall has reached {reading.rain_daily * 25.4:.1f} mm.",
                trigger_value=reading.rain_daily,
                threshold_value=rain_inches,
                recommended_actions="Skip watering today. Check for standing water. "
                "Ensure drainage is clear.",
                expires_at=datetime.utcnow() + timedelta(hours=24),
            )
            alerts.append(alert)

        # Only notify for new alerts after the database commit.
        # Group related alert types (e.g., frost and freeze are related)
        cold_alerts = {"frost_warning", "freeze_warning"}

        notifications = []
        for alert in alerts:
            # Check for existing alerts of the same type OR related types
            if alert.alert_type in cold_alerts:
                # Check all cold-related alerts
                existing_result = await db.execute(
                    select(WeatherAlert)
                    .where(WeatherAlert.alert_type.in_(cold_alerts))
                )
            else:
                existing_result = await db.execute(
                    select(WeatherAlert)
                    .where(WeatherAlert.alert_type == alert.alert_type)
                )

            existing_alerts = existing_result.scalars().all()

            # Check if any dismissed alerts exist - if so, respect the user's dismissal
            # and don't create a new alert (they've already seen and handled it)
            dismissed_exists = any(not a.is_active for a in existing_alerts)
            if dismissed_exists:
                logger.debug(f"Skipping {alert.alert_type} - dismissed alert exists")
                continue

            # Polling replaces active rows. Only push new events or frost escalation.
            now = datetime.utcnow()
            active_types = {
                old.alert_type for old in existing_alerts
                if old.expires_at is None or old.expires_at > now
            }
            if not active_types or (
                alert.alert_type == "freeze_warning" and "freeze_warning" not in active_types
            ):
                notifications.append({
                    "title": alert.title, "severity": alert.severity.value,
                    "message": alert.message, "recommended_actions": alert.recommended_actions,
                })

            # Delete only active alerts (not dismissed ones) when replacing
            for old_alert in existing_alerts:
                if old_alert.is_active:
                    await db.delete(old_alert)

            # Add the new alert
            db.add(alert)
            logger.warning(f"Weather alert created: {alert.title}")

        await db.commit()
        if notifications and not config_settings.is_dev_instance:
            from routers.settings import get_setting
            from services.email import EmailService

            if await get_setting(db, "ntfy_weather") == "true":
                for item in notifications:
                    await ntfy_client.publish(
                        f"⚠️ {item['title']} · Isaac",
                        f"{item['message']}\n{item['recommended_actions'] or ''}".strip(),
                    )
            recipients = await get_setting(db, "email_recipients")
            if recipients and await get_setting(db, "email_alerts_enabled") == "true":
                email = await EmailService.get_configured_service(db)
                for item in notifications:
                    await email.send_weather_alert(item, to=recipients)
        return alerts

    def get_weather_summary(self, reading: WeatherReading) -> Dict[str, Any]:
        """Generate a summary of current weather for dashboard"""
        wind_directions = [
            "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
            "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"
        ]
        wind_dir_str = ""
        if reading.wind_direction is not None:
            idx = round(reading.wind_direction / 22.5) % 16
            wind_dir_str = wind_directions[idx]

        # Get soil moisture (use first available sensor)
        soil_moisture = None
        if reading.soil_moisture_1 is not None:
            soil_moisture = reading.soil_moisture_1
        elif reading.soil_moisture_2 is not None:
            soil_moisture = reading.soil_moisture_2
        elif reading.soil_moisture_3 is not None:
            soil_moisture = reading.soil_moisture_3
        elif reading.soil_moisture_4 is not None:
            soil_moisture = reading.soil_moisture_4

        return {
            "source": reading.source or "awn",
            "temperature": reading.temp_outdoor,
            "feels_like": reading.feels_like,
            "humidity": reading.humidity_outdoor,
            "wind_speed": reading.wind_speed,
            "wind_gust": reading.wind_gust,
            "wind_direction": wind_dir_str,
            "rain_today": reading.rain_daily,
            "rain_rate": reading.rain_rate,
            "uv_index": reading.uv_index,
            "pressure": reading.pressure_relative,
            "soil_moisture": soil_moisture,
            "reading_time": reading.reading_time.isoformat() if reading.reading_time else None,
        }


async def get_soil_moisture_status(db: AsyncSession) -> Dict[str, Any]:
    """
    Get current soil moisture status and whether plants should skip watering.
    Returns dict with moisture level and skip_watering boolean.
    """
    # Check if soil moisture feature is enabled
    enabled_result = await db.execute(
        select(AppSetting).where(AppSetting.key == "awn_soil_moisture_enabled")
    )
    enabled_setting = enabled_result.scalar_one_or_none()
    is_enabled = enabled_setting and enabled_setting.value == "true"

    if not is_enabled:
        return {
            "enabled": False,
            "moisture": None,
            "threshold": None,
            "skip_watering": False,
            "message": "Soil moisture sensor not enabled"
        }

    # Get threshold
    threshold_result = await db.execute(
        select(AppSetting).where(AppSetting.key == "awn_soil_moisture_threshold")
    )
    threshold_setting = threshold_result.scalar_one_or_none()
    threshold = 50  # default
    if threshold_setting and threshold_setting.value:
        try:
            threshold = int(threshold_setting.value)
        except ValueError:
            pass

    # Get latest weather reading with soil moisture
    from models.weather import WeatherReading
    result = await db.execute(
        select(WeatherReading)
        .where(WeatherReading.soil_moisture_1.isnot(None))
        .order_by(desc(WeatherReading.reading_time))
        .limit(1)
    )
    reading = result.scalar_one_or_none()

    if not reading:
        return {
            "enabled": True,
            "moisture": None,
            "threshold": threshold,
            "skip_watering": False,
            "message": "No soil moisture data available"
        }

    # Use first available sensor
    moisture = (
        reading.soil_moisture_1 or
        reading.soil_moisture_2 or
        reading.soil_moisture_3 or
        reading.soil_moisture_4
    )

    skip_watering = moisture is not None and moisture >= threshold

    return {
        "enabled": True,
        "moisture": moisture,
        "threshold": threshold,
        "skip_watering": skip_watering,
        "reading_time": reading.reading_time.isoformat() if reading.reading_time else None,
        "message": f"Soil is {'wet enough' if skip_watering else 'dry'} ({moisture}%)"
    }
