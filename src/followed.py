"""Canales que el dueño quiere seguir: qué les funciona muy por encima de lo suyo. Se aprende el mecanismo, nunca la historia."""
from __future__ import annotations

import json
import logging
import statistics
from datetime import datetime, timezone
from typing import Any

from googleapiclient.errors import HttpError

from .config import ROOT
from .state_store import write_json

log = logging.getLogger("canales")

FILE = ROOT / "state" / "canales.json"


def _length(text: str) -> int:
    from .panel import seconds
    return seconds(text)


def study(videos: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """Los que más superan lo normal del canal, comparando cortos con cortos y largos con largos."""
    result = []
    for short in (True, False):
        group = [v for v in videos if (v["segundos"] <= 180) == short and v["dias"] >= 2]
        if len(group) < 5:
            continue
        normal = max(statistics.median(v["vistas"] for v in group), 1)
        result += [{**v, "veces": round(v["vistas"] / normal, 1), "corto": short} for v in group if v["vistas"] >= 1.8 * normal]
    return sorted(result, key=lambda v: -v["veces"])[:6]


def update(youtube: Any, handles: list[str]) -> dict[str, Any]:
    known = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    now, result = datetime.now(timezone.utc), {}
    for handle in handles:
        try:
            items = youtube.channels().list(part="snippet,statistics,contentDetails", forHandle=handle).execute().get("items", [])
            if not items:
                result[handle] = {"error": "No existe"}
                continue
            c = items[0]
            rows = youtube.playlistItems().list(part="contentDetails", playlistId=c["contentDetails"]["relatedPlaylists"]["uploads"], maxResults=50).execute().get("items", [])
            ids = ",".join(r["contentDetails"]["videoId"] for r in rows)
            videos = [{"id": v["id"], "titulo": v["snippet"]["title"][:120], "vistas": int(v["statistics"]["viewCount"]), "segundos": _length(v["contentDetails"].get("duration", "")),
                       "fecha": v["snippet"]["publishedAt"][:10], "dias": (now - datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))).days}
                      for v in (youtube.videos().list(part="snippet,statistics,contentDetails", id=ids).execute().get("items", []) if ids else []) if "viewCount" in v.get("statistics", {})]
            result[handle] = {"nombre": c["snippet"]["title"], "suscriptores": int(c["statistics"].get("subscriberCount", 0)), "videos": study(videos, now), "fecha": now.date().isoformat()}
        except (HttpError, KeyError, ValueError) as exc:
            log.warning("%s: %s", handle, type(exc).__name__)
            result[handle] = known.get(handle, {"error": "Ahora no se puede leer"})
    write_json(FILE, result)
    return result


def as_trends(form: str) -> list[dict[str, Any]]:
    """Para el analista: títulos ajenos que han triunfado."""
    known = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    return [{"titulo": v["titulo"], "vistas": v["vistas"], "veces_lo_normal": v["veces"], "fecha": v["fecha"], "duracion": v["segundos"], "canal_elegido_por_el_dueño": True}
            for c in known.values() for v in c.get("videos", []) if v["corto"] == (form == "short")]
