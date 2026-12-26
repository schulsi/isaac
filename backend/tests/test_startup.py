"""Run with python -m unittest discover -s tests from backend/."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class StartupTest(unittest.TestCase):
    def test_backend(self):
        # Import in a fresh process so settings, logs and SQLite stay isolated.
        with tempfile.TemporaryDirectory() as work:
            env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]),
                       DATABASE_URL="sqlite+aiosqlite:///./data/test.db",
                       TIMEZONE="Europe/Berlin", LATITUDE="52.52", LONGITUDE="13.405",
                       MQTT_HOST="", SECRET_KEY="test-only", ISAAC_SECRET_BACKEND="file")
            subprocess.run([sys.executable, __file__], cwd=work, env=env,
                           check=True, timeout=60)


def smoke_test():
    from unittest.mock import patch
    from fastapi.testclient import TestClient
    from main import app
    from models.users import User, UserRole
    from routers.auth import require_auth
    from services.scheduler import SchedulerService
    from services.encryption import encrypt_value, is_value_decryptable
    from admin import cli

    assert cli and is_value_decryptable(encrypt_value("example"))
    assert not is_value_decryptable("enc::invalid")
    with (
        patch.object(SchedulerService, "schedule_sunset_reminder"),
        patch.object(SchedulerService, "schedule_daily_digest"),
        TestClient(app, client=("127.0.0.1", 50000)) as client,
    ):
        health = client.get("/health")
        assert health.status_code == 200 and health.json()["scheduler_running"]
        app.dependency_overrides[require_auth] = lambda: User(id=2, role=UserRole.VIEWER)
        assert client.get("/settings/mqtt/status/").status_code == 403
        app.dependency_overrides[require_auth] = lambda: User(id=1, role=UserRole.ADMIN)
        assert client.get("/settings/mqtt/status/").json()["state"] == "disabled"
        settings = client.get("/settings/").json()["settings"]
        assert settings["timezone"]["value"] == "Europe/Berlin"
        assert settings["time_format"]["value"] == "24h"
        with patch("services.weather.DWDForecastService.get_current_observation", return_value={
            "temp_outdoor": 32, "humidity_outdoor": 72, "feels_like": 30,
            "wind_speed": 5, "wind_direction": "SW", "text_description": "Cloudy",
            "timestamp": "2026-03-29T01:00:00+00:00",
        }):
            dashboard = client.get("/dashboard/").json()
            assert dashboard["weather"]["temperature"] == 32
            assert len(dashboard["sun_moon"]["sunrise"]) == 5
            assert client.get("/weather/current/").json()["source"] == "dwd-icon"
        with patch("services.weather.DWDForecastService.get_warnings", return_value=None):
            assert client.get("/weather/warnings/").status_code == 503
        with patch("services.permapeople.lookup", return_value=[
            {"fields": {"name": "Sweet pepper", "indoor_start": "8 weeks before last frost"}}
        ]) as lookup:
            preview = client.get("/seeds/permapeople/", params={"q": "pepper"})
            assert preview.is_success, preview.text
            lookup.assert_awaited_with(seed=True, q="pepper", companions=None)
            assert client.get("/plants/permapeople/?companions=42").is_success
            lookup.assert_awaited_with(seed=False, q=None, companions=42)
            assert client.get("/seeds/").json() == []
        seed = client.post("/seeds/", json=preview.json()[0]["fields"]).json()
        assert client.get(f"/seeds/{seed['id']}/").json()["indoor_start"] == "8 weeks before last frost"
        other = client.post("/seeds/", json={"name": "Erdnuss"}).json()
        seed_url = f"/seeds/{seed['id']}/"
        assert client.post("/seeds/", json={"name": "Erdnuss"}).status_code == 409
        conflict = client.patch(seed_url, json={"name": "Erdnuss", "variety": "Test"})
        assert conflict.status_code == 409 and "Erdnuss" in conflict.json()["detail"]
        unchanged = client.get(seed_url).json()
        assert unchanged["name"] == "Sweet pepper" and unchanged["variety"] is None
        assert client.delete(f"/seeds/{other['id']}/").is_success
        assert client.patch(seed_url, json={"name": "Erdnuss"}).is_success
        assert client.patch(seed_url, json={"name": "Erdnuss"}).is_success
        assert client.post("/seeds/", json={"name": "Erdnuss"}).status_code == 409
        assert client.patch(seed_url, json={"name": "Sweet pepper"}).is_success
        replacement = client.post("/seeds/", json={"name": "Erdnuss"})
        assert replacement.is_success and replacement.json()["id"] != other["id"]
        assert client.delete(f"/seeds/{replacement.json()['id']}/").is_success
        assert client.patch(seed_url, json={"name": None}).status_code == 422
        plan = {"seed_id": seed["id"], "count": 5, "start_date": "2021-02-01",
                "outdoor_date": "2021-05-20", "location": "Kitchen", "channel": "off"}
        created = client.post("/garden/beds/", json={"name": "North", "layout_cm": {
            "width": 120, "length": 240, "column": 30, "row": 30}})
        assert created.is_success, created.text
        bed = created.json()
        assert (bed["rows"], bed["cols"]) == (8, 4)
        batch = client.post("/garden/batches/", json=plan)
        assert batch.is_success, batch.text
        current = client.get("/garden/batches/").json()["batches"][0]
        path = f"/garden/batches/{current['id']}/"
        reserve = {**current, "action": "edit", "when": current["start_date"],
                   "reservation_bed_id": bed["id"], "reserve_count": 3, "first_cell": [5, 2]}
        assert client.patch(path, json={**reserve, "first_cell": [8, 0]}).status_code == 409
        saved = client.patch(path, json=reserve)
        assert saved.is_success and saved.json()["stage"] == "planned", saved.text
        cells = client.get("/garden/beds/").json()[0]["plantings"]
        assert any((p["grid_row"], p["grid_col"]) == (5, 2) for p in cells)
        assert len(cells) == 3 and all(p["reserved"] and p["planted_date"] == "2021-05-20" for p in cells)
        moved = client.patch(f"/garden/beds/{bed['id']}/plantings/{cells[0]['id']}/", json={"grid_row": 4})
        assert moved.is_success and moved.json()["grid_row"] == 4, moved.text
        current = client.get("/garden/batches/").json()["batches"][0]
        changed = client.patch(f"/garden/batches/{current['id']}/",
                               json={**current, "action": "advance", "when": "2021-02-01"})
        assert changed.is_success, changed.text
        assert client.get("/garden/batches/").json()["batches"][0]["stage"] == "sown"
        assert client.get("/garden/events/?year=2021").json()[0]["batch_stage"] == "sown"
        assert client.get("/garden/journal/").json()[0]["seed_id"] == seed["id"]
        item = client.post("/lists/", json={"name": "Garden"}).json()
        params = {"list_id": item["id"]}
        task = client.post("/tasks/", json={"title": "Water herbs", **params})
        assert task.is_success
        assert client.get("/tasks/", params=params).json()[0]["id"] == task.json()["id"]
        assert client.delete(f"/lists/{item['id']}").is_success
        assert client.get("/tasks/", params=params).json() == []


if __name__ == "__main__":
    smoke_test()
