# Isaac - Docker Deployment

Run these commands from a checkout of [schulsi/isaac](https://github.com/schulsi/isaac). The images use Python 3.15 and Node.js 26.

## Quick Start

```bash
cd docker

# First installation only
cp .env.example .env
# Replace SECRET_KEY in .env with the output of openssl rand -hex 32

# Build and start
docker compose up -d --build

# Open https://localhost on the host (self-signed certificate)
# Complete the setup wizard to create your admin account
```

## Germany

For an existing installation, keep your current `.env` and encryption key.
Set `TIMEZONE=Europe/Berlin`, `LATITUDE` and `LONGITUDE` in `docker/.env`
using decimal points. Rebuild with `docker compose up -d --build` from
this directory. In Settings, check the coordinates and timezone and choose
24h. Saved settings override the example values. The default location is 79268 Bötzingen (48.0764, 7.7248).

The backend sends coordinates to [Open-Meteo](https://open-meteo.com/en/docs/dwd-api)
for DWD ICON forecasts and to the [DWD geoserver](https://maps.dwd.de/)
for municipal warnings. The dashboard checks warnings every five minutes.
If the service is unavailable, consult [DWD](https://www.dwd.de/warnungen)
directly. A configured Ambient Weather station still supplies local readings.

The UI converts weather, animal weights, garden beds and vehicle distances
to metric units. The API retains the original units. New bed layouts retain centimetres alongside the legacy inch fields.
Odometers round to whole miles in storage. Monetary amounts display in
euros without exchange-rate conversion. Adjust the example frost dates
(15 May and 15 October) and hardiness zone to match your garden.

## Environment Variables

See `.env.example` for all available options. Key settings:

| Variable | Required | Description |
|----------|----------|-------------|
| `SECRET_KEY` | Yes | Encryption key for sensitive data |
| `TIMEZONE` | No | Your timezone (default: Europe/Berlin) |
| `LATITUDE` / `LONGITUDE` | No | Your location for weather/sunrise data |
| `ISAAC_PORT` | No | HTTPS port for the web UI (default: 443) |
| `PERMAPEOPLE_KEY_ID` / `PERMAPEOPLE_KEY_SECRET` | No | Both values enable [plant and seed lookup](../README.md#permapeople-lookup). |
| `MQTT_HOST` / `MQTT_TOPICS` | No | [Monitor sensor messages](../docs/mqtt.md) from an existing broker. Leave the host empty to disable. |
| `MQTT_WEATHER_TOPIC` | No | Exact topic for live metric JSON weather observations |
| `NTFY_TOPIC` | No | Shared topic for reminders. Leave empty to disable push. |
| `NTFY_SERVER` | No | Server base URL, defaults to `https://ntfy.sh` |
| `NTFY_TOKEN` | No | Publish token for a protected topic |

After editing `.env`, run `docker compose up -d` from this directory.
See [ntfy setup and testing](../README.md#ntfy-push-notifications).

## Data Persistence

Compose mounts the database, uploaded files and any file-based encryption key
in `/app/backend/data` and logs in `/app/backend/logs`. These volumes persist
across rebuilds. Keep a separate protected copy of `docker/.env`.

### Backup

From `docker/`, stop the application to avoid writes during the backup.
The command uses the backend service's data volume, including its Compose
project prefix. Store the resulting archive securely outside the checkout.

```bash
umask 077
archive="$HOME/isaac-data-$(date +%Y%m%d-%H%M%S).tar.gz"
docker compose stop && docker compose run --rm --no-deps -T backend tar -czf - -C /app/backend/data . > "$archive"
docker compose up -d
tar -tzf "$archive" | grep 'levi.db$'
```

### Restore

Use a fresh Compose project with an empty data volume and the matching
`.env` file. Set `archive` to the path of the verified backup. Run from
`docker/` and check your records before retiring the previous installation.

```bash
docker compose build
docker compose run --rm --no-deps -T backend tar -xzf - -C /app/backend/data < "$archive" && docker compose up -d
```

### Updating

Back up first and read the [backend compatibility notes](../backend/RESTORATION.md).
From `docker/`, run the following commands.

```bash
git pull --ff-only && docker compose up -d --build
docker compose ps
```

## Stopping

```bash
docker compose down        # Stop containers (data preserved)
docker compose down -v     # Stop and DELETE all data
```

## Architecture

```
Browser → nginx:443 (frontend container, self-signed TLS)
            ├── /api/* → proxy to backend:8000
            └── /* → serve React SPA

Backend container (port 8000)
    └── /app/backend/data/ (Docker volume)
            ├── levi.db          (SQLite database)
            ├── plant_photos/    (uploaded photos)
            ├── animal_photos/
            └── ...
```
