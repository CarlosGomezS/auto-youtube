"""Guarda los vídeos ya montados que aún faltan en alguna red, para reintentar sin gastar voz otra vez.

Se usan los archivos adjuntos de una publicación (release) del propio repositorio: es gratis y no engorda el historial.
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import requests

from .media import MediaError, request

log = logging.getLogger("almacen")

API, TAG = "https://api.github.com", "videos-pendientes"


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}


def _release() -> dict:
    repo = f"{API}/repos/{os.environ['GITHUB_REPOSITORY']}/releases"
    try:
        return request("GET", f"{repo}/tags/{TAG}", headers=_headers()).json()
    except requests.HTTPError as exc:
        if exc.response is None or exc.response.status_code != 404:
            raise
    return request("POST", repo, headers=_headers(), json={
        "tag_name": TAG, "name": "Vídeos pendientes de repartir", "prerelease": True,
        "body": "Almacén automático: vídeos ya montados que aún faltan en alguna red. Se borran solos."}).json()


def save(video: Path, name: str, kind: str = ".mp4") -> str:
    """Dirección del vídeo guardado, o '' si no se ha podido guardar."""
    if not os.environ.get("GITHUB_TOKEN"):
        return ""
    try:
        url = _release()["upload_url"].split("{")[0]
        asset = request("POST", url, params={"name": f"{name}_{int(time.time())}{kind}"}, data=video.read_bytes(), timeout=600,
                        headers={**_headers(), "Content-Type": "video/mp4" if kind == ".mp4" else "application/zip"}).json()
        log.info("Vídeo guardado para reintentarlo sin volver a crearlo: %s", name)
        return asset["url"]
    except (requests.RequestException, MediaError, KeyError) as exc:
        log.warning("No se ha podido guardar el vídeo: %s", exc)
        return ""


def load(url: str, target: Path) -> Path:
    target.write_bytes(request("GET", url, timeout=600, headers={**_headers(), "Accept": "application/octet-stream"}).content)
    return target


def remove(url: str) -> None:
    try:
        request("DELETE", url, headers=_headers())
    except (requests.RequestException, MediaError) as exc:
        log.warning("No se ha podido borrar el vídeo guardado: %s", exc)
