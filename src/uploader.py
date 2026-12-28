"""Subida desatendida y resumible a YouTube con un refresh_token de OAuth 2.0."""
from __future__ import annotations

import json
import logging
import random
import socket
import time
from pathlib import Path
from typing import Any

import httplib2
from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from .config import require_env
from .quota import QuotaExceeded, QuotaTracker

log = logging.getLogger("subida")

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
RETRIABLE_STATUS = {408, 429, 500, 502, 503, 504}
RETRIABLE_ERRORS = (httplib2.HttpLib2Error, ConnectionError, socket.timeout, TimeoutError, TransportError)
CHUNK = 8 * 1024 * 1024  # múltiplo de 256 KB, como exige la API


class UploadError(RuntimeError):
    """La subida no se ha completado."""


class UploadLimit(UploadError):
    """YouTube no admite más vídeos del canal por ahora: hay que esperar, no repetirlo."""


def error_reason(error: HttpError) -> str:
    try:
        return json.loads(error.content)["error"]["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def is_retriable(error: HttpError) -> bool:
    return error.resp.status in RETRIABLE_STATUS or error_reason(error) in {"rateLimitExceeded", "userRateLimitExceeded"}


def explain_refresh_error(detail: str) -> str:
    """Señala qué secreto hay que corregir."""
    if "client was not found" in detail:
        return "YOUTUBE_CLIENT_ID no es correcto: Google no encuentra ese cliente. Cópialo de nuevo, entero"
    if "invalid_client" in detail:
        return "YOUTUBE_CLIENT_SECRET no corresponde a YOUTUBE_CLIENT_ID. Cópialo de nuevo"
    if "unauthorized_client" in detail:
        return "YOUTUBE_REFRESH_TOKEN se creó con otro cliente: genera uno con tu ID y tu secreto puestos en OAuth Playground"
    return ("YOUTUBE_REFRESH_TOKEN está caducado, revocado o mal copiado. Comprueba que la app OAuth esté 'En producción' "
            "(en 'Prueba' caduca a los 7 días) y repite el paso 5 del README")


def build_uploader_client() -> Any:
    if not require_env("YOUTUBE_CLIENT_ID").endswith(".apps.googleusercontent.com"):
        raise UploadError("YOUTUBE_CLIENT_ID no es correcto: debe acabar en .apps.googleusercontent.com")
    credentials = Credentials(
        token=None, refresh_token=require_env("YOUTUBE_REFRESH_TOKEN"), client_id=require_env("YOUTUBE_CLIENT_ID"),
        client_secret=require_env("YOUTUBE_CLIENT_SECRET"), token_uri="https://oauth2.googleapis.com/token", scopes=SCOPES)
    try:
        credentials.refresh(Request())
    except RefreshError as exc:
        raise UploadError(explain_refresh_error(str(exc))) from exc
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def build_body(script: dict[str, Any], opts: dict[str, Any], credits: list[str], publish_at: str = "") -> dict[str, Any]:
    description = script["description"]
    if opts["include_stock_credits"] and credits:
        extra = "\n\nImágenes de stock:\n" + "\n".join(credits)
        if len(description) + len(extra) <= 4900:
            description += extra
    return {
        "snippet": {
            "title": script["title"][:100], "description": description.replace("<", "").replace(">", ""),
            "tags": script["tags"], "categoryId": str(opts["category_id"]),
            "defaultLanguage": opts["language_code"], "defaultAudioLanguage": opts["language_code"],
        },
        "status": {
            # Siempre explícito: si se omite, YouTube publica en 'public'.
            # Programado: YouTube exige que esté en privado hasta la hora prevista.
            "privacyStatus": "private" if publish_at else opts["privacy_status"],
            **({"publishAt": publish_at} if publish_at else {}),
            "selfDeclaredMadeForKids": bool(opts["made_for_kids"]),
            "containsSyntheticMedia": bool(opts["contains_synthetic_media"]),
        },
    }


def resumable_upload(request: Any, max_retries: int = 8, sleep: Any = time.sleep) -> dict[str, Any]:
    """Envía por bloques; un corte reanuda desde el último bloque confirmado."""
    response, failures = None, 0
    while response is None:
        try:
            progress, response = request.next_chunk()
            failures = 0
            if progress:
                log.info("Subido %d %%", int(progress.progress() * 100))
            continue
        except HttpError as exc:
            if not is_retriable(exc):
                if error_reason(exc) == "uploadLimitExceeded":
                    raise UploadLimit("El canal ha llegado a su tope de subidas en 24 horas") from exc
                raise UploadError(f"YouTube rechaza la subida ({exc.resp.status} {error_reason(exc)})") from exc
            cause: Exception = exc
        except RETRIABLE_ERRORS as exc:
            cause = exc
        failures += 1
        if failures > max_retries:
            raise UploadError(f"Subida abandonada tras {max_retries} reintentos") from cause
        delay = min(2 ** failures, 120) + random.random()
        log.warning("Error temporal (%s); reintento %d/%d en %.0f s", type(cause).__name__, failures, max_retries, delay)
        sleep(delay)
    if "id" not in response:
        raise UploadError("YouTube no ha devuelto el ID del vídeo")
    return response


def upload_video(youtube: Any, video: Path, body: dict[str, Any], quota: QuotaTracker, notify: bool) -> str:
    quota.charge("videos.insert")
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
    response = resumable_upload(youtube.videos().insert(
        part="snippet,status", body=body, media_body=media, notifySubscribers=notify))
    actual, wanted = response.get("status", {}).get("privacyStatus"), body["status"]["privacyStatus"]
    if actual and actual != wanted:
        log.warning("Se pidió '%s' pero YouTube lo ha dejado en '%s'", wanted, actual)
    log.info("Vídeo subido: https://youtu.be/%s (%s)", response["id"], actual or wanted)
    return response["id"]


def upload_thumbnail(youtube: Any, video_id: str, image: Path, quota: QuotaTracker) -> bool:
    """Un fallo aquí no invalida la subida: el vídeo ya está en el canal."""
    try:
        quota.charge("thumbnails.set")
        youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(image), mimetype="image/jpeg")
                                 ).execute(num_retries=3)
        return True
    except HttpError as exc:
        hint = " (verifica el teléfono en youtube.com/verify)" if exc.resp.status == 403 else ""
        log.warning("Miniatura no subida: %s %s%s", exc.resp.status, error_reason(exc), hint)
    except (QuotaExceeded, *RETRIABLE_ERRORS) as exc:
        log.warning("Miniatura no subida: %s", exc)
    return False
