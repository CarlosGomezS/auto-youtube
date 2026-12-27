"""Envío del vídeo a tu Telegram. Si falla, nunca estropea la ejecución."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import requests

from .media import MediaError, request

log = logging.getLogger("telegram")

MAX_BYTES = 49_000_000  # los bots de Telegram admiten archivos de hasta 50 MB


def send_to_telegram(video: Path, script: dict[str, Any], status: str) -> bool:
    """Manda el vídeo con su título y, aparte, la descripción lista para copiar."""
    token, chat = (os.environ.get(n, "").strip() for n in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"))
    if not token or not chat:
        log.info("Telegram sin configurar: no se envía el vídeo")
        return False
    base = f"https://api.telegram.org/bot{token}"
    caption = f"{script['title']}\n\n{status}"[:1000]
    try:
        if video.stat().st_size <= MAX_BYTES:
            request("POST", f"{base}/sendVideo", timeout=300, files={"video": (video.name, video.read_bytes(), "video/mp4")},
                    data={"chat_id": chat, "caption": caption, "supports_streaming": "true"})
        else:
            request("POST", f"{base}/sendMessage", data={"chat_id": chat, "text": caption + "\n\nEl vídeo pesa demasiado para "
                                                         "Telegram: descárgalo en GitHub, en Artifacts."})
        details = f"{script['description']}\n\nEtiquetas: {', '.join(script['tags'])}"
        request("POST", f"{base}/sendMessage", data={"chat_id": chat, "text": details[:4000],
                                                     "disable_web_page_preview": "true"})
    except (requests.RequestException, MediaError, OSError) as exc:
        log.warning("No se ha podido enviar a Telegram: %s", exc)
        return False
    log.info("Vídeo enviado a Telegram")
    return True
