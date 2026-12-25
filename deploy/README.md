# Manual deployment on Linux

For a complete installation with Nginx and HTTPS, follow the [Docker guide](../docker/README.md).
This directory contains example systemd units for a manual installation.
The commands below assume a checkout in `/opt/isaac`, Python 3.15 and Node.js 26.

## Build the application

```bash
cd /opt/isaac/backend
python3.15 -m venv venv
venv/bin/python -m pip install -r requirements.txt
cd ../frontend
npm ci
npm run build
```

For a new installation, copy [backend/.env.example](../backend/.env.example)
to `backend/.env`. Replace the sample values and set a persistent `SECRET_KEY`.
For an existing installation, preserve the current environment and
[encryption key](../backend/RESTORATION.md).

Review [the backend service](isaac-backend.service.example) and change the
user, group and paths to match your host. Ensure the service account can
write to `backend/data` and `/opt/isaac/logs`. For a local reverse proxy,
bind Uvicorn to `127.0.0.1`. Install your edited unit as
`/etc/systemd/system/isaac-backend.service` and run `sudo systemctl daemon-reload`.
Configure your web server to serve `frontend/dist` with an SPA fallback
and forward `/api/` to the backend on port 8000, stripping the prefix.
The [kiosk unit](isaac-kiosk.service.example) is optional.

## Configuration

Set your own coordinates and timezone in `backend/.env` and check the saved
location in Settings. The example uses Bötzingen, Germany.

```dotenv
TIMEZONE=Europe/Berlin
LATITUDE=48.0764
LONGITUDE=7.7248
```

[ntfy](../README.md#ntfy-push-notifications) works independently of email.
Ambient Weather station credentials are optional for [DWD forecasts](../docker/README.md#germany).

### Ambient Weather station

```dotenv
AWN_API_KEY=your_api_key
AWN_APP_KEY=your_app_key
```

### Email notifications

Example SMTP configuration for Proton Mail

```
SMTP_HOST=smtp.protonmail.ch
SMTP_PORT=587
SMTP_USER=your_email@protonmail.com
SMTP_PASSWORD=your_smtp_token
```

---

## Optional Features

### Translation (DeepL)
Get a free API key: https://www.deepl.com/pro-api
```
DEEPL_API_KEY=your_key:fx
```
Then enable in Settings > Display Settings > Translation

### Cloudflare Tunnel
1. Create a tunnel in Cloudflare Zero Trust dashboard
2. Get the tunnel token
3. Install with: `sudo cloudflared service install <TOKEN>`

### Calendar Sync (CalDAV)
```
CALDAV_URL=http://127.0.0.1:5232
CALDAV_USERNAME=user
CALDAV_PASSWORD=password
```

---

## Service Management

```bash
# Start/Stop/Restart
sudo systemctl start isaac-backend
sudo systemctl stop isaac-backend
sudo systemctl restart isaac-backend

# View logs
journalctl -u isaac-backend -f

# Check status
sudo systemctl status isaac-backend

# Enable/Disable auto-start
sudo systemctl enable isaac-backend
sudo systemctl disable isaac-backend
```

---

## Directory Structure

```
/opt/isaac/
├── backend/          # Python FastAPI backend
│   ├── venv/         # Python virtual environment
│   ├── data/         # SQLite database
│   ├── logs/         # Application logs
│   └── .env          # Configuration
├── frontend/         # React frontend
│   └── dist/         # Built frontend files
├── deploy/           # Example systemd units
├── certs/            # SSL certificates
└── logs/             # Service logs
```

---

## Troubleshooting

### Backend won't start
```bash
# Check logs
journalctl -u isaac-backend -n 50

# Test manually
cd /opt/isaac/backend
source venv/bin/activate
python -c "import main"
```

### Frontend not loading
```bash
# Rebuild frontend
cd /opt/isaac/frontend
npm ci
npm run build
```

### Database issues
```bash
# Check database
sqlite3 /opt/isaac/backend/data/levi.db ".tables"

# Backup database
sqlite3 /opt/isaac/backend/data/levi.db ".backup /opt/isaac/backend/data/levi.db.backup"
```

### Permission issues

Check the service user in the installed unit and verify its access to the
database directory and log files.
