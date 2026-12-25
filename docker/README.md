# Isaac - Docker Deployment

Run Isaac using Docker Compose. This is the easiest way to get started.

## Quick Start

```bash
cd docker

# Create your environment file
cp .env.example .env
# Edit .env with your settings (at minimum, set SECRET_KEY)

# Build and start
docker compose up -d --build

# Open https://localhost in your browser (accept the self-signed cert warning)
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
to metric units. The API retains the original units. Beds and odometers
round to whole inches and miles in storage. Monetary amounts display in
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

## Data Persistence

All data is stored in Docker volumes:

- **isaac-data** — Database, photos, uploads
- **isaac-logs** — Application logs

Data persists across container restarts and rebuilds.

### Backup

```bash
# Backup the database
docker compose exec backend cp data/levi.db data/levi.db.backup
docker compose cp backend:/app/backend/data/levi.db.backup ./backup-$(date +%Y%m%d).db

# Backup the entire data volume
docker run --rm -v isaac-data:/data -v $(pwd):/backup alpine tar czf /backup/isaac-data-$(date +%Y%m%d).tar.gz -C /data .
```

### Restore

```bash
# Restore database from backup
docker compose cp ./backup-20260224.db backend:/app/backend/data/levi.db
docker compose restart backend
```

## Updating

```bash
cd docker
git pull
docker compose up -d --build
```

The database auto-migrates on startup — no manual migration steps needed.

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
