"""Permisos ampliados del dueño del canal: cambiar vídeos y leer la audiencia. La subida no depende de ellos."""
from __future__ import annotations

import logging
import os
from typing import Any

from google.auth.exceptions import GoogleAuthError, RefreshError
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials

log = logging.getLogger("permisos")

BASE = "https://www.googleapis.com/auth/"
SCOPES = {"subir": "youtube.upload", "cambiar": "youtube", "audiencia": "yt-analytics.readonly", "dinero": "yt-analytics-monetary.readonly"}
SECRETS = ("YOUTUBE_REFRESH_TOKEN", "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET")


def credentials(kind: str) -> Credentials | None:
    """None si no se ha dado ese permiso."""
    token, client, secret = (os.environ.get(n, "").strip() for n in SECRETS)
    if not (token and client and secret):
        return None
    found = Credentials(token=None, refresh_token=token, client_id=client, client_secret=secret,
                        token_uri="https://oauth2.googleapis.com/token", scopes=[BASE + SCOPES[kind]])
    try:
        found.refresh(Request())
    except RefreshError as exc:
        log.info("Permiso «%s»: no (%s)", kind, str(exc)[:80])
        if "invalid_scope" not in str(exc):
            raise
        return None
    # Google puede conceder menos de lo pedido sin quejarse.
    granted = getattr(found, "granted_scopes", None)
    return found if not granted or BASE + SCOPES[kind] in granted else None


def session(kind: str) -> AuthorizedSession | None:
    found = credentials(kind)
    return AuthorizedSession(found) if found else None


def permissions() -> dict[str, Any]:
    """{permiso: True | False | None}. None es «no se sabe» (corte de red)."""
    result: dict[str, Any] = {}
    for kind in SCOPES:
        try:
            result[kind] = credentials(kind) is not None
        except RefreshError as exc:
            # invalid_grant: Google ha retirado el permiso entero y ya no se puede ni subir.
            result[kind] = False if "invalid_grant" in str(exc) else None
        except GoogleAuthError:
            result[kind] = None
    return result
