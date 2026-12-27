"""Listas de reproducción: agrupa los vídeos publicados por tipo de historia para que YouTube enlace uno con otro."""
from __future__ import annotations

import json
import logging
import time
from typing import Any

import requests
from google.auth.exceptions import GoogleAuthError

from . import owner
from .config import ROOT
from .state_store import write_json
from .themes import EMOTIVE_FIELDS

log = logging.getLogger("listas")

FILE = ROOT / "state" / "listas.json"
API = "https://www.googleapis.com/youtube/v3/"
PER_RUN = 40   # cada vídeo añadido gasta 50 de las 10.000 unidades diarias
SMALLEST = 3   # una lista con uno o dos vídeos no anima a seguir
LISTS = {
    "largos": ("Historias emotivas para escuchar con calma", "Relatos largos, varios en cada vídeo, para escuchar sin prisa."),
    "familia": ("Historias de familia que emocionan", "Madres, padres, hermanos y abuelos en relatos breves."),
    "amor": ("Historias de amor que emocionan", "Amores primeros, tardíos y de toda la vida."),
    "encuentros": ("Vecinos, amigos y desconocidos buenos", "Gente corriente que un día hizo algo por otra persona."),
    "caminos": ("Segundas oportunidades y vueltas a casa", "Perdones, comienzos, viajes y sueños cumplidos tarde."),
    "oficios": ("Historias de oficios y de pueblos", "Relojeros, maestras, marineros, taxistas y otros relatos de gente que trabaja."),
}
FIELDS = {
    "familia": ("madres e hijos", "padres e hijos", "hermanos", "abuelos y nietos"),
    "amor": ("primer amor", "amor en la madurez", "un matrimonio de muchos años", "amor que se va"),
    "encuentros": ("amistad de toda la vida", "vecinos", "compañeros de trabajo", "animales fieles", "soledad y compañía", "desconocidos buenos", "el equipo del barrio", "invierno y Navidad"),
    "caminos": ("perdón entre dos que no se hablaban", "segundas oportunidades", "empezar de cero", "emigrar y volver", "promesas cumplidas", "sueños cumplidos tarde", "adiós a una casa", "trenes y viajes"),
}


def list_for(form: str, field: str | None) -> str | None:
    if form == "long":
        return "largos"
    found = next((name for name, fields in FIELDS.items() if field in fields), None)
    return found or ("oficios" if field in EMOTIVE_FIELDS else None)


def missing(rows: dict[str, list[dict[str, Any]]], known: dict[str, Any]) -> dict[str, list[str]]:
    """{lista: vídeos ya publicados que aún no están en ella}, solo de listas que ya tienen cuerpo."""
    groups: dict[str, list[str]] = {}
    for form, videos in rows.items():
        for v in videos:
            name = list_for(form, v.get("field"))
            if name and v.get("youtube_id") and not v.get("cancelled") and (v["networks"].get("youtube") or {}).get("public"):
                groups.setdefault(name, []).append(v["youtube_id"])
    result = {}
    for name, ids in groups.items():
        have = known.get(name, {}).get("videos", [])
        new = [i for i in ids if i not in have]
        if new and (have or len(new) >= SMALLEST):
            result[name] = new
    return result


def _add(session: Any, playlist: str, video: str, sleep: Any = time.sleep) -> requests.Response:
    """Una lista recién creada tarda unos segundos en admitir vídeos, y YouTube rechaza los que llegan muy seguidos."""
    for attempt in range(5):
        answer = session.post(API + "playlistItems", params={"part": "snippet"}, timeout=60, json={
            "snippet": {"playlistId": playlist, "resourceId": {"kind": "youtube#video", "videoId": video}}})
        if answer.status_code not in (409, 500, 503) and "playlistNotFound" not in answer.text:
            break
        sleep(4 * (attempt + 1))
    sleep(1)
    return answer


def run(rows: dict[str, list[dict[str, Any]]], enabled: bool) -> dict[str, Any]:
    known = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    todo = missing(rows, known) if enabled else {}
    try:
        session = owner.session("cambiar") if todo else None
        added = 0
        for name, ids in todo.items() if session else ():
            if name not in known:
                title, text = LISTS[name]
                made = session.post(API + "playlists", params={"part": "snippet,status"}, timeout=60, json={
                    "snippet": {"title": title, "description": f"{text} Relatos de ficción.", "defaultLanguage": "es"}, "status": {"privacyStatus": "public"}})
                made.raise_for_status()
                known[name] = {"id": made.json()["id"], "titulo": title, "videos": []}
                write_json(FILE, known)  # enseguida: si luego falla algo, no se crea dos veces
            for video in ids[:PER_RUN - added]:
                answer = _add(session, known[name]["id"], video)
                if answer.status_code == 404 and "videoNotFound" in answer.text:
                    continue  # el vídeo se ha borrado
                answer.raise_for_status()
                known[name]["videos"].append(video)
                added += 1
        if added:
            log.info("%d vídeos añadidos a las listas", added)
    except (requests.RequestException, GoogleAuthError, KeyError, ValueError) as exc:
        detail = exc.response.text[:200] if isinstance(exc, requests.HTTPError) and exc.response is not None else str(exc)
        log.warning("Listas a medias: %s", " ".join(detail.split()))
    write_json(FILE, known)
    return known
