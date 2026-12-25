"""Optional shared push channel for Isaac reminders and weather warnings."""
import re

import httpx
from loguru import logger

from config import settings


async def publish(title: str, message: str, *, manual_test: bool = False) -> bool:
    topic = settings.ntfy_topic.strip()
    if not topic or (settings.is_dev_instance and not manual_test):
        return False
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", topic):
        logger.warning("Invalid NTFY_TOPIC, skipping push")
        return False

    # Keep UTF-8 payloads within ntfy's default message limit.
    if len(message.encode()) > 4000:
        message = message.encode()[:3990].decode(errors="ignore") + "…"
    headers = {}
    if settings.ntfy_token:
        headers["Authorization"] = f"Bearer {settings.ntfy_token}"
    try:
        # Publish JSON at the server root so the topic stays out of URL logs.
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.post(
                settings.ntfy_server.rstrip("/") + "/",
                headers=headers,
                json={"topic": topic, "title": title, "message": message},
            )
            response.raise_for_status()
        return True
    except Exception as exc:
        # HTTP exceptions can include credentials. Keep other channels running.
        logger.warning("ntfy push failed ({})", type(exc).__name__)
        return False
