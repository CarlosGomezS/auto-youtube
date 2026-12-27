"""Avisos en el móvil con ntfy.sh (gratis, sin cuenta). El canal es secreto: nunca se escribe en los registros."""
from __future__ import annotations

import logging
import os
import statistics
from datetime import datetime
from typing import Any

import requests

from .media import MediaError, request

log = logging.getLogger("avisos")

NAMES = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram"}
APP = "https://carlosgomezs.github.io/auto-youtube/"


def send(title: str, text: str, link: str = APP) -> bool:
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        return False
    try:
        request("POST", "https://ntfy.sh/", attempts=2, timeout=20, json={"topic": topic, "title": title, "message": text, "click": link})
        return True
    except (requests.RequestException, MediaError) as exc:  # la dirección no lleva el canal: va en el cuerpo
        log.warning("Aviso sin enviar: %s", type(exc).__name__)
        return False


def number(value: float) -> str:
    return f"{int(value):,}".replace(",", ".")


def pick(rows: dict[str, list[dict[str, Any]]], local: datetime, permissions: dict[str, Any], broken: list[str],
         told: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """[(clave, título, texto, enlace)] de lo que merece un aviso y aún no se ha dicho."""
    found: list[tuple[str, str, str, str]] = []
    for form, videos in rows.items():
        for name in NAMES:
            seen = [(v, v["networks"][name]) for v in videos if (v["networks"].get(name) or {}).get("views") is not None]
            if len(seen) < 5:
                continue
            normal = statistics.median(n["views"] for _, n in seen)
            for video, n in seen:
                # Escalones: se vuelve a avisar cuando sigue creciendo mucho.
                step = next((s for s in (100000, 25000, 5000, 1000) if n["views"] >= s), 0) if form == "short" else \
                    next((s for s in (50000, 10000, 1000, 200) if n["views"] >= s), 0)
                if step and n["views"] >= 4 * max(normal, 25) and n["days"] <= 30:
                    found.append((f"tiro:{name}:{video['id']}:{step}", "🚀 Este vídeo va como un tiro",
                                  f"«{video['title']}» lleva {number(n['views'])} visitas en {NAMES[name]}.", n.get("url") or APP))
    if permissions.get("subir") is False:
        found.append((f"permiso:{local.date()}", "YouTube te necesita", "No se pueden subir vídeos: hay que renovar el permiso. Los pasos están en Mando > Conexiones.", APP))
    for name in broken:
        found.append((f"buffer:{name}:{local.date()}", f"{NAMES.get(name, name)} te necesita", "Se ha desconectado de Buffer. Entra en buffer.com y vuelve a conectarlo.", "https://publish.buffer.com/channels"))
    if local.hour >= 21:
        today = [(v, n) for videos in rows.values() for v in videos for name, n in v["networks"].items()
                 if name == "youtube" and n.get("sent") and datetime.fromisoformat(n["sent"].replace("Z", "+00:00")).astimezone(local.tzinfo) .date() == local.date()
                 and datetime.fromisoformat(n["sent"].replace("Z", "+00:00")) <= local]
        if today:
            found.append((f"dia:{local.date()}", "Los vídeos de hoy", f"Han salido {len(today)} en YouTube. Llevan {number(sum(n['views'] or 0 for _, n in today))} visitas.", APP))
    return [f for f in found if f[0] not in told]


def run(rows: dict[str, list[dict[str, Any]]], local: datetime, permissions: dict[str, Any], broken: list[str], told: dict[str, Any]) -> None:
    """`told` se guarda con el pulso. De noche no se molesta: lo pendiente sale por la mañana."""
    if not os.environ.get("NTFY_TOPIC", "").strip() or not 9 <= local.hour < 23:
        return
    for key, title, text, link in pick(rows, local, permissions, broken, told)[:4]:
        if send(title, text, link):
            told[key] = local.date().isoformat()
    for key in sorted(told, key=lambda k: told[k])[:-400]:
        del told[key]
