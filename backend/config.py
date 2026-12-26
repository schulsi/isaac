"""
Isaac Configuration
Environment-based settings for the farm assistant
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
from pathlib import Path


def get_version() -> str:
    """Read version from VERSION file"""
    version_file = Path(__file__).parent.parent / "VERSION"
    if version_file.exists():
        return version_file.read_text().strip()
    return "1.0.0"


class Settings(BaseSettings):
    # Application
    app_name: str = "Isaac"
    app_version: str = Field(default_factory=get_version)
    debug: bool = False
    is_dev_instance: bool = False  # Set to True for dev environment

    # Database (using levi.db for backwards compatibility)
    database_url: str = "sqlite+aiosqlite:///./data/levi.db"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # Timezone & Location
    timezone: str = "Europe/Berlin"
    usda_zone: str = "7b"
    latitude: float = 48.0764  # 79268 Bötzingen
    longitude: float = 7.7248

    # Ambient Weather API
    awn_api_key: Optional[str] = Field(default=None, description="Ambient Weather API Key")
    awn_app_key: Optional[str] = Field(default=None, description="Ambient Weather Application Key")
    weather_poll_interval: int = 300  # seconds (5 minutes)

    permapeople_key_id: str = Field(default="", repr=False)
    permapeople_key_secret: str = Field(default="", repr=False)

    # Optional MQTT subscriber. An empty host disables the integration.
    mqtt_host: str = ""
    mqtt_port: int = Field(default=1883, ge=1, le=65535)
    mqtt_tls: bool = False
    mqtt_username: str = ""
    mqtt_password: str = Field(default="", repr=False, exclude=True)
    mqtt_topics: str = "isaac/#"
    mqtt_weather_topic: str = ""
    mqtt_weather_max_age_minutes: int = Field(default=30, ge=1)

    @property
    def mqtt_weather_enabled(self) -> bool:
        return bool(self.mqtt_host.strip() and self.mqtt_weather_topic.strip())

    # Optional ntfy push notifications
    ntfy_server: str = "https://ntfy.sh"
    ntfy_topic: str = ""
    ntfy_token: str = ""

    # Email Settings (Protonmail)
    smtp_host: str = "smtp.protonmail.ch"
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_from: Optional[str] = None
    notification_email: Optional[str] = None
    email_alerts_enabled: bool = True

    # CalDAV Settings
    caldav_url: Optional[str] = Field(default=None, description="CalDAV server URL")
    caldav_username: Optional[str] = Field(default=None, description="CalDAV username")
    caldav_password: Optional[str] = Field(default=None, description="CalDAV password")
    caldav_calendar_name: str = Field(default="Isaac Tasks", description="Calendar name for tasks")

    # Alert Thresholds
    frost_warning_temp: float = 35.0  # Fahrenheit
    freeze_warning_temp: float = 32.0
    heat_warning_temp: float = 95.0
    wind_warning_speed: float = 25.0  # mph
    rain_warning_inches: float = 2.0  # daily accumulation

    # Paths
    data_dir: Path = Path("./data")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
