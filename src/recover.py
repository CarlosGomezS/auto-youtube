"""Rescata un vídeo ya creado cuyo turno falló al publicarlo: usa la carpeta output/ de ese turno y no gasta voz.

    VIDEO_FORMAT=short python -m src.recover carpeta
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import planner, settings
from .config import ROOT, load_config
from .logging_utils import setup_logging
from .main import publish, story_details, summarize
from .quota import QuotaTracker
from .state_store import StateStore

log = logging.getLogger("rescate")


def main() -> int:
    setup_logging()
    from .uploader import build_uploader_client
    folder, cfg, now = Path(sys.argv[1]), load_config(), datetime.now(timezone.utc)
    form = cfg["content"]["format"]
    script, idea = (json.loads((folder / n).read_text(encoding="utf-8")) for n in ("guion.json", "tema.json"))
    state = StateStore(ROOT / cfg["state"]["processed_file"], cfg["state"]["topic_similarity"])
    if any(e.get("title") == script["title"] for e in state.entries):
        log.info("Ese vídeo ya está publicado")
        return 0
    decided = settings.load()
    decided["count"][form] = {n: max(c, 1) for n, c in decided["count"][form].items()}
    moments = planner.plan(form, decided, planner.full(form, state.entries), now)
    if not moments:
        log.error("No hay ninguna hora libre hoy ni mañana")
        return 1
    lines = [f"### Rescatado: {script['title']}", ""]
    publish(cfg, state, QuotaTracker(ROOT / cfg["state"]["quota_file"], cfg["quota"]), build_uploader_client(), folder / "video.mp4",
            next(folder.glob("*.jpg"), folder / "x"), script,
            {"video_id": f"rescate:{script['title']}", "source_title": "", "topic": script["topic"], "theme": ("novela" if script.get("world") else "historias") if form == "long" else "emotivo", "title": script["title"],
             "field": None, "style": None, "voice": None, "twist": script["original_angle"][:300], "clips": [], "sound": None, **story_details(script, form)},
            moments, list(moments), [], lines)
    summarize(lines)
    log.info("Tema: %s", idea["tema"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
