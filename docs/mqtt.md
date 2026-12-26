# MQTT sensors

Isaac can subscribe to an existing MQTT broker, such as Mosquitto. It starts
with the backend, retries failed connections after 2 to 60 seconds and stops
with the backend. No gateway or weather station is needed to test reception.

## Monitor topics

Set the following in `docker/.env` or `backend/.env` for a manual installation.
Replace the example hostname with one reachable from the backend. Inside a
container, `localhost` refers to that container.

```dotenv
MQTT_HOST=broker.example.org
MQTT_PORT=8883
MQTT_TLS=true
MQTT_USERNAME=isaac
MQTT_PASSWORD=
MQTT_TOPICS=isaac/#
MQTT_WEATHER_TOPIC=
MQTT_WEATHER_MAX_AGE_MINUTES=30
```

- Leave `MQTT_HOST` empty to disable MQTT. Set the password locally if required.
  Grant the Isaac account read access only to the sensor topics it needs.
- TLS uses the backend's trusted CA certificates and verifies the broker hostname.
  The defaults are plain TCP on port 1883 for a trusted private network.
- `MQTT_TOPICS` accepts comma-separated MQTT filters, e.g.
  `garden/+/temperature,isaac/tank/#`. Avoid overlapping filters and topics
  carrying credentials or personal data. Isaac subscribes at QoS 0.
- Deploy one backend process per subscriber. Each process subscribes independently.

From `docker/`, run `docker compose up -d --build` for the first update.
After changing only the environment, run `docker compose up -d` to recreate
the backend. For a manual installation, install the updated requirements,
rebuild the frontend and restart the backend.

Open **Settings → MQTT sensors** as an administrator. The section refreshes
every five seconds while open. It shows the last message for up to 32 topics,
with the reception time, retained flag and a preview of up to 512 characters.
Messages must be UTF-8 and at most 16 KiB. Previews and counters live in
memory and reset on restart. Isaac does not publish to the broker.

## Test without a sensor

With `MQTT_TOPICS=isaac/#` and an empty weather topic, send a message from
a separate publisher using its own broker credentials. For a local test
broker on port 1883 that accepts anonymous publishing, run this on the broker host.

```sh
mosquitto_pub -h 127.0.0.1 -t isaac/test -m '{"temperature":18.4,"humidity":67}'
```

The preview should appear under `isaac/test`. A connected status alone confirms
the subscription, not that a device has sent data. If no messages arrive,
check broker access rules, the filter, spelling and letter case.

## Optional weather station

Set `MQTT_WEATHER_TOPIC=isaac/garden/weather` to enable **one** exact station
topic. Isaac subscribes to it automatically, even outside the monitor filters.
This takes precedence over Ambient Weather. The dashboard and current weather
API fall back to DWD ICON when there is no recent MQTT reading. The default
freshness window is 30 minutes from receipt. Forecasts still use DWD ICON.

Publish one complete JSON object per observation. For ChirpStack, use the
device's exact uplink topic and a codec that puts the same fields in the
decoded `object`. Isaac uses the server reception time. Publish live readings
only. A retained replay on subscription is shown in the monitor and skipped
for weather storage. Live messages may trigger weather warnings and affect
watering decisions.

```json
{
  "temperature": 18.4,
  "humidity": 67,
  "pressure": 1013.2,
  "wind_speed_kmh": 12.5,
  "rain_today_mm": 4.2,
  "soil_moisture": 42
}
```

| JSON field | Unit and meaning |
| --- | --- |
| `temperature` | Required outdoor temperature in °C |
| `feels_like` | Apparent temperature in °C |
| `humidity` | Relative humidity in % |
| `pressure` | Relative air pressure in hPa |
| `wind_speed_kmh`, `wind_gust_kmh` | km/h |
| `wind_direction` | Degrees from north |
| `rain_today_mm` | Daily counter in mm, reset at local midnight. Used for watering checks. |
| `rain_total_mm` | Lifetime counter in mm, stored separately from daily rain |
| `rain_rate_mm_h` | Rain rate in mm/h |
| `soil_moisture` or `soil_moisture_1` through `soil_moisture_4` | Soil moisture in %. The unnumbered field maps to channel 1. |
| `soil_temp_1`, `soil_temp_2` | Soil temperature in °C |
| `solar_radiation`, `uv_index` | W/m² and UV index |

Use JSON numbers without unit suffixes. The backend converts to the existing
weather database units. Unknown fields appear only in the preview. Invalid
station messages are marked in Settings and do not replace the last reading.
