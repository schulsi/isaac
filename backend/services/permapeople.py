"""Read-only lookups. Only explicit search terms and public catalogue IDs leave Isaac."""
import re

import httpx
from fastapi import HTTPException

from config import settings

BASE = "https://permapeople.org"


def temperature(text):
    """Convert unambiguous Fahrenheit ranges only, leaving mixed text intact."""
    match = re.fullmatch(r"(-?\d+(?:\.\d+)?)(?:\s*[-–]\s*(-?\d+(?:\.\d+)?))?\s*°?\s*f", text, re.I)
    if not match:
        return text
    values = [round((float(n) - 32) / 1.8, 1) for n in match.groups() if n]
    return "–".join(f"{n:g}" for n in values) + " °C"


def profile(row, seed):
    if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] <= 0:
        return None
    attrs = row.get("data")
    data = {a["key"].strip().lower(): str(a["value"]).strip()
            for a in (attrs if isinstance(attrs, list) else [])
            if isinstance(a, dict) and isinstance(a.get("key"), str)
            and isinstance(a.get("value"), (str, float, int)) and not isinstance(a["value"], bool)}
    name = row.get("name")
    if not isinstance(name, str) or not name.strip():
        return None
    name = name.strip()
    latin = row.get("scientific_name")
    german = data.get("german name", "")
    variety = row.get("type") == "Variety"
    fields = {}

    def add(key, value, limit=50):
        if isinstance(value, str) and 0 < len(value.strip()) <= limit:
            fields[key] = value.strip()

    add("name", name if variety else german or name, 100)
    add("latin_name", latin, 150)
    if variety:
        add("variety", name, 100)
    add("grow_zones", data.get("usda hardiness zone"))
    add("spacing" if seed else "plant_spacing", data.get("plant spacing") or data.get("spacing"))
    add("soil_type" if seed else "soil_requirements", data.get("soil type"), 100 if seed else 500)
    light = data.get("light requirement", "").lower().replace(" ", "_")
    if light in {"full_sun", "partial_sun", "partial_shade", "full_shade"}:
        fields["sun_requirement"] = light
    frost = data.get("frost sensitive", "").lower()
    if frost in {"true", "yes", "false", "no"}:
        fields["frost_sensitive"] = frost in {"true", "yes"}
    water = data.get("water requirement", "").lower()
    if seed:
        add("water_requirement", {"dry": "low", "moist": "moderate", "wet": "high"}.get(water))
        add("optimal_germ_temp", temperature(data.get("germination temperature", "")))
        add("indoor_start", data.get("indoor start") or data.get("propagation - transplanting"), 100)
        add("sow_months", data.get("sowing months"))
        add("harvest_months", data.get("harvest months"))
        add("growing_notes", data.get("propagation - direct sowing"), 2000)
        add("ph_range", data.get("soil ph"))
        add("planting_depth", data.get("sowing depth") or data.get("planting depth"))
        add("row_spacing", data.get("row spacing"))
        add("days_to_germination", data.get("days to germination") or data.get("germination time"))
        add("days_to_maturity", data.get("days to maturity"))
    elif water in {"dry", "moist", "wet"}:
        fields["moisture_preference"] = water
    link = row.get("link")
    if not isinstance(link, str) or not re.fullmatch(r"/plants/[\w-]+/?", link):
        link = f"/plants/{row['id']}"
    return {"id": row["id"], "name": name, "german": german, "url": BASE + link, "fields": fields}


async def lookup(*, seed, q=None, companions=None):
    key = settings.permapeople_key_id.strip()
    secret = settings.permapeople_key_secret.strip()
    if not key or not secret:
        raise HTTPException(503, "Configure PERMAPEOPLE_KEY_ID and PERMAPEOPLE_KEY_SECRET on the server first.")
    params = {"per_page": 12}
    if companions is None:
        if not q or len(q.strip()) < 2:
            raise HTTPException(422, "Enter at least two characters.")
        path = "/search"
        params["q"] = q.strip()
    else:
        path = f"/plants/{companions}/companions"
    try:
        async with httpx.AsyncClient(timeout=7, follow_redirects=False) as client:
            response = await client.get(BASE + "/api" + path, params=params, headers={
                "x-permapeople-key-id": key, "x-permapeople-key-secret": secret,
            })
            if response.status_code in (401, 403):
                raise HTTPException(502, "Permapeople rejected the server credentials. Check both API keys.")
            if response.status_code == 429:
                raise HTTPException(429, "Permapeople request limit reached. Try again later.")
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("plants"), list):
                raise ValueError("Invalid catalogue response")
            return [item for row in payload["plants"][:12] if (item := profile(row, seed))]
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Permapeople is unavailable. Try again later.") from None
