"""Registro en consola y fichero que elimina cualquier clave antes de escribir."""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

SECRET_NAMES = (
    "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "YOUTUBE_API_KEY", "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET",
    "YOUTUBE_REFRESH_TOKEN", "PEXELS_API_KEY", "PIXABAY_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY",
    "BUFFER_API_KEY", "GITHUB_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
)
# Los errores de googleapiclient y requests incluyen la URL completa, con ?key=...
PATTERNS = (
    re.compile(r"((?:[?&]|\b)(?:key|access_token|refresh_token|client_secret)=)[^&\s\"'>]+", re.I),
    re.compile(r"(Bearer\s+)[\w.\-/+=]+", re.I),
)


def redact(text: str) -> str:
    for name in SECRET_NAMES:
        value = os.environ.get(name, "").strip()
        if len(value) >= 6:
            text = text.replace(value, "***")
    for pattern in PATTERNS:
        text = pattern.sub(r"\1***", text)
    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))  # incluye las trazas de excepción


def setup_logging(log_file: Path | None = None) -> None:
    formatter = RedactingFormatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, mode="w", encoding="utf-8"))
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.INFO)
    for handler in handlers:
        handler.setFormatter(formatter)
        root.addHandler(handler)
    for noisy in ("httpx", "httpx2", "httpcore", "google_genai", "urllib3", "googleapiclient.discovery_cache"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
