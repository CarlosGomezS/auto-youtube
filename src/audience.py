"""Cuánto aguanta la gente cada vídeo y en qué segundo se va (YouTube Analytics). Sin el permiso, todo sigue igual.

Los ingresos nunca se guardan en claro: el repositorio es público. Se cifran con el canal secreto de avisos, que solo conocen
los secretos de GitHub y la app del dueño.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from google.auth.exceptions import GoogleAuthError

from . import owner
from .config import ROOT
from .state_store import write_json

log = logging.getLogger("audiencia")

FILE = ROOT / "state" / "audiencia.json"
API = "https://youtubeanalytics.googleapis.com/v2/reports"
SHORTS_CURVE, MIN_VIEWS = 25, 40  # con menos visitas la curva es ruido
FAILURES = (requests.RequestException, GoogleAuthError, ValueError, KeyError)


def _report(session: Any, start: str, metrics: str, **more: Any) -> list[list[Any]]:
    end = datetime.now(timezone.utc).date().isoformat()
    answer = session.get(API, params={"ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": metrics, **more}, timeout=60)
    answer.raise_for_status()
    return answer.json().get("rows") or []


def reading(curve: list[list[float]], seconds: float, text: str) -> dict[str, Any]:
    """Resume una curva [[parte del vídeo, espectadores]]: cuántos pasan de los primeros segundos y dónde se van más de golpe."""
    points = [(r * seconds, w) for r, w in curve]
    start = points[0][1] or 1
    begin = min(3.0, seconds * .1)
    hold = next((w for t, w in points if t >= begin), start) / start
    # Caída más fuerte en una ventana del 8 % del vídeo, sin contar el arranque ni la despedida.
    size = max(2, round(len(points) * .08))
    falls = [(points[i][1] - points[i + size][1], i) for i in range(len(points) - size) if points[i][0] >= begin and points[i + size][0] <= seconds * .93]
    result: dict[str, Any] = {"pasan_del_arranque": round(min(hold, 1.5) * 100)}
    half = next((t for t, w in points if w < start / 2), None)
    if half is not None:
        result["mitad_s"] = round(half, 1)
    if falls and max(falls)[0] >= .03 * start:
        fall, i = max(falls)
        words = text.split()
        near = int(points[i][0] / seconds * len(words))
        result.update(caida_s=round(points[i][0], 1), caida=round(fall / start * 100), frase=" ".join(words[max(0, near - 5):near + 9]))
    step = max(1, len(points) // 24)
    result["curva"] = [round(w / start, 2) for _, w in points[::step]]
    return result


def seal(data: Any, secret: str) -> str:
    """AES-GCM; la app lo abre con WebCrypto y la misma clave."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    key = hashlib.sha256(f"ingresos:{secret}".encode()).digest()
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, json.dumps(data).encode(), None)).decode()


def income(start: str) -> str | None:
    """Ingresos cifrados, o None si el canal aún no cobra o falta el permiso."""
    secret = os.environ.get("NTFY_TOPIC", "").strip()
    session = owner.session("dinero") if secret else None
    if not session:
        return None
    try:
        days = _report(session, start, "estimatedRevenue", dimensions="day", currency="EUR")
        videos = _report(session, start, "estimatedRevenue", dimensions="video", currency="EUR", sort="-estimatedRevenue", maxResults=100)
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code in (400, 403):
            return None  # el canal todavía no está en el programa de socios
        raise
    return seal({"dias": dict(days), "videos": dict(videos)}, secret)


def public_hours(session: Any, start: str, youtube: Any) -> tuple[float, int]:
    """(horas, vídeos) de los largos que siguen públicos: los borrados o en privado no cuentan para cobrar."""
    rows = _report(session, start, "estimatedMinutesWatched", dimensions="video", filters="creatorContentType==videoOnDemand",
                   sort="-estimatedMinutesWatched", maxResults=200)
    ids, alive = [r[0] for r in rows], set()
    for i in range(0, len(ids), 50):
        items = youtube.videos().list(part="status", id=",".join(ids[i:i + 50])).execute().get("items", [])
        alive |= {v["id"] for v in items if v["status"]["privacyStatus"] == "public"}
    return round(sum(m for v, m in rows if v in alive) / 60, 1), len(alive)


def reach(session: Any, start: str, by_id: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Cuántos se quedan en vez de pasar de largo, cuántos lo comparten y, en los largos, por dónde llega la gente."""
    found: dict[str, dict[str, Any]] = {}

    def ask(metrics: str, **extra: Any) -> list[list[Any]]:
        """Cada dato por separado: juntos, YouTube contesta a veces con un error y se perderían todos."""
        try:
            return _report(session, start, metrics, **extra)
        except FAILURES as exc:
            log.warning("Sin el dato «%s»: %s", metrics, str(exc)[:160])
            return []

    for video, views, engaged in ask("views,engagedViews", dimensions="video", sort="-views", maxResults=200):
        if video in by_id and views >= MIN_VIEWS:
            found.setdefault(video, {})["se_quedan"] = round(100 * min(engaged / views, 1), 1)
    for video, views, shares in ask("views,shares", dimensions="video", sort="-views", maxResults=200):
        if video in by_id and views >= MIN_VIEWS:
            found.setdefault(video, {})["compartidos"] = shares
    for video in [v for v, r in by_id.items() if r.get("form") == "long"][-8:]:
        ways = {k: n for k, n in ask("views", dimensions="insightTrafficSourceType", filters=f"video=={video}") if n}
        if ways:
            found.setdefault(video, {})["llegan_por"] = ways
    return found


def update(rows: list[dict[str, Any]], now: datetime, youtube: Any = None) -> dict[str, Any]:
    """Lee lo nuevo y lo guarda. `rows`: vídeos con id, seconds, text, form."""
    known = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    known["fecha"], known["permisos"] = now.isoformat(timespec="seconds"), owner.permissions()
    known.pop("falta_api", None)
    try:
        session = owner.session("audiencia")
        if session:
            year, quarter = ((now - timedelta(days=d)).date().isoformat() for d in (365, 90))
            by_id = {r["id"]: r for r in rows}
            stats = _report(session, year, "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
                            dimensions="video", sort="-views", maxResults=200)
            videos = known.setdefault("videos", {})
            for video, views, _, seconds, percent, subs in stats:
                if video in by_id:
                    videos[video] = {**videos.get(video, {}), "media_s": round(seconds), "porcentaje": round(percent, 1), "suscriptores": subs, "visitas": views}
            for video, extra in reach(session, year, by_id).items():
                if video in videos:
                    videos[video].update(extra)
            watched = {kind: minutes / 60 for kind, minutes in _report(session, year, "estimatedMinutesWatched", dimensions="creatorContentType")}
            shorts = {kind: views for kind, views in _report(session, quarter, "views", dimensions="creatorContentType")}
            find = lambda table, *names: sum(v for k, v in table.items() if re.sub(r"[^a-z]", "", str(k).lower()) in names)  # noqa: E731
            known["horas_todas"] = round(find(watched, "videoondemand", "livestream"), 1)
            known.pop("horas", None)
            if youtube:
                try:
                    known["horas"], alive = public_hours(session, year, youtube)
                    known["horas_dia"] = dict(sorted({**known.get("horas_dia", {}), now.date().isoformat(): known["horas"]}.items())[-60:])
                    log.info("Horas en un año: %s en total, %s en los %d largos públicos", known["horas_todas"], known["horas"], alive)
                except Exception as exc:  # noqa: BLE001 - sin este dato se sigue pudiendo apuntar a mano
                    log.warning("No se saben las horas de los vídeos públicos: %s", str(exc)[:200])
            known["visitas_shorts_90"] = int(find(shorts, "shorts"))
            due = [v for v in videos if v in by_id and by_id[v].get("seconds") and videos[v]["visitas"] >= MIN_VIEWS
                   and videos[v]["visitas"] >= 1.2 * videos[v].get("curva_visitas", 0)]
            for video in sorted(due, key=lambda v: -videos[v]["visitas"])[:SHORTS_CURVE]:
                curve = _report(session, year, "audienceWatchRatio", dimensions="elapsedVideoTimeRatio", filters=f"video=={video}")
                if len(curve) >= 20:
                    videos[video].update(reading(curve, by_id[video]["seconds"], by_id[video].get("text", "")), curva_visitas=videos[video]["visitas"])
        sealed = income((now - timedelta(days=90)).date().isoformat())
        if sealed:
            known["ingresos"] = sealed
    except FAILURES as exc:
        body = exc.response.text if isinstance(exc, requests.HTTPError) and exc.response is not None else str(exc)
        known["falta_api"] = "SERVICE_DISABLED" in body or "accessNotConfigured" in body
        log.warning("No se ha podido leer la audiencia: %s", body[:300])
    write_json(FILE, known)
    return known


def attach(videos: list[dict[str, Any]]) -> None:
    """Añade a cada vídeo lo que se sabe de cuánto lo aguantan. Lo usan las notas, las lecciones y la app."""
    found = (json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}).get("videos", {})
    for video in videos:
        data = found.get(video.get("youtube_id") or "")
        if data and "youtube" in video["networks"]:
            video["networks"]["youtube"]["watch"] = data["media_s"]
            video["retencion"] = {k: data[k] for k in ("media_s", "porcentaje", "suscriptores", "pasan_del_arranque", "mitad_s", "caida_s", "caida", "frase", "curva", "se_quedan", "compartidos", "llegan_por") if k in data}
