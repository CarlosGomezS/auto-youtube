"""La cara del canal: banner, descripción, marca de agua, vídeo de portada y lo que no debe verse. Lo lanza el workflow «Cara del canal».

    HACER=cara|portada|ocultar|lista|miniatura VALOR=... python -m src.brand
"""
from __future__ import annotations

import logging
import os
import sys
from typing import Any

import requests

from . import owner
from .config import ROOT
from .logging_utils import setup_logging
from .manage import FAILURES, VIDEOS, ChangeError, youtube_body

log = logging.getLogger("canal")

API = "https://www.googleapis.com/youtube/v3/"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/"
FOLDER = ROOT / "assets" / "canal"
KEYWORDS = '"historias de familia" "historias emotivas" "relatos cortos" "historias para reflexionar" "relatos en español" "historias de perdón" audiorrelatos'


def _channel(session: Any) -> dict[str, Any]:
    found = session.get(API + "channels", params={"part": "id,brandingSettings", "mine": "true"}, timeout=60)
    found.raise_for_status()
    items = found.json().get("items") or []
    if not items:
        raise ChangeError("No se encuentra el canal")
    return items[0]


def _save(session: Any, channel: dict[str, Any], image: str = "", **changes: str) -> None:
    """YouTube borra lo que no se le devuelve: se parte de lo que ya hay."""
    settings = {"channel": {**channel["brandingSettings"]["channel"], **changes}}
    if image:
        settings["image"] = {"bannerExternalUrl": image}
    session.put(API + "channels", params={"part": "brandingSettings"}, json={"id": channel["id"], "brandingSettings": settings}, timeout=60).raise_for_status()


def face(session: Any) -> None:
    channel = _channel(session)
    log.info("Descripción anterior: %s", str(channel["brandingSettings"]["channel"].get("description", "")).replace("\n", " / "))
    sent = session.post(UPLOAD + "channelBanners/insert", params={"uploadType": "media"}, data=(FOLDER / "banner.png").read_bytes(),
                        headers={"Content-Type": "image/png"}, timeout=120)
    sent.raise_for_status()
    _save(session, channel, sent.json()["url"], description=(FOLDER / "descripcion.txt").read_text(encoding="utf-8").strip(), keywords=KEYWORDS)
    log.info("Banner, descripción y palabras clave: hechos")
    mark = session.post(UPLOAD + "watermarks/set", params={"uploadType": "multipart", "channelId": channel["id"]}, files=[
        ("body", (None, '{"timing": {"type": "offsetFromStart", "offsetMs": "0"}}', "application/json; charset=UTF-8")),
        ("media", ("marca.png", (FOLDER / "marca.png").read_bytes(), "image/png"))], timeout=60)
    mark.raise_for_status()
    log.info("Marca de agua: hecha")


def front(session: Any, video: str) -> None:
    """El vídeo que ve primero quien no está suscrito."""
    _save(session, _channel(session), unsubscribedTrailer=video)
    log.info("Vídeo de portada: %s", video)


def hide(session: Any, videos: list[str]) -> None:
    """En privado: no se borra nada y se puede volver atrás."""
    for video in videos:
        found = session.get(VIDEOS, params={"part": "snippet,status", "id": video}, timeout=60)
        found.raise_for_status()
        items = found.json().get("items") or []
        if not items:
            raise ChangeError(f"YouTube no encuentra {video}")
        part, body = youtube_body(items[0], "cancelar", "", "")
        session.put(VIDEOS, params={"part": part}, json=body, timeout=60).raise_for_status()
        log.info("En privado: %s", items[0]["snippet"]["title"])


def hide_list(session: Any, playlist: str) -> None:
    found = session.get(API + "playlists", params={"part": "snippet,status", "id": playlist}, timeout=60)
    found.raise_for_status()
    items = found.json().get("items") or []
    if not items:
        raise ChangeError("YouTube no encuentra esa lista")
    old = items[0]["snippet"]
    snippet = {k: old[k] for k in ("title", "description", "defaultLanguage") if k in old}
    session.put(API + "playlists", params={"part": "snippet,status"}, timeout=60,
                json={"id": playlist, "snippet": snippet, "status": {"privacyStatus": "private"}}).raise_for_status()
    log.info("Lista en privado: %s", old["title"])


def cover(session: Any, video: str) -> None:
    """La miniatura guardada en assets/miniaturas con el identificador del vídeo."""
    file = next((f for f in (ROOT / "assets" / "miniaturas").glob("*.jpg") if f.stem == video), None)
    if not file:
        raise ChangeError("No hay miniatura preparada para ese vídeo")
    session.post(UPLOAD + "thumbnails/set", params={"uploadType": "media", "videoId": video}, data=file.read_bytes(),
                 headers={"Content-Type": "image/jpeg"}, timeout=120).raise_for_status()
    log.info("Miniatura cambiada: %s", video)


def main() -> int:
    setup_logging()
    action, value = os.environ.get("HACER", ""), os.environ.get("VALOR", "").strip()
    try:
        session = owner.session("cambiar")
        if not session:
            raise ChangeError("Falta el permiso para cambiar el canal")
        if action == "cara":
            face(session)
        elif action in ("portada", "ocultar", "lista", "miniatura") and value:
            {"portada": front, "ocultar": lambda s, v: hide(s, v.split()), "lista": hide_list, "miniatura": cover}[action](session, value)
        else:
            raise ChangeError("No se entiende qué hacer")
    except (*FAILURES, ChangeError) as exc:
        detail = exc.response.text[:400] if isinstance(exc, requests.HTTPError) and exc.response is not None else str(exc)
        log.error("No se ha podido: %s", " ".join(detail.split()))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
