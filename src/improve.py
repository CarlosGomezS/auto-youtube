"""Mejoras del día: canales a seguir, segunda oportunidad a los vídeos flojos, listas de reproducción y resumen del domingo."""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any

from . import followed, playlists, planner, rescue, settings, weekly
from .config import ROOT, load_config, require_env
from .llm import PROVIDERS
from .logging_utils import setup_logging
from .outlier_finder import build_youtube_reader

log = logging.getLogger("mejoras")


def main() -> int:
    setup_logging()
    os.environ["VIDEO_FORMAT"] = "short"
    cfg, decided, now = load_config(), settings.load(), datetime.now(timezone.utc)
    llm = PROVIDERS[cfg["script"]["provider"]](cfg["script"])
    panel = json.loads((ROOT / "state" / "panel.json").read_text(encoding="utf-8"))
    rows: dict[str, list[dict[str, Any]]] = {f: [v for v in panel["videos"] if v["form"] == f] for f in ("short", "long")}
    failed = 0
    fresh = weekly.FILE.exists() and json.loads(weekly.FILE.read_text(encoding="utf-8"))["fecha"] == now.date().isoformat()
    tasks = [("canales", lambda: followed.update(build_youtube_reader(require_env("YOUTUBE_API_KEY")), decided["channels"])),
             ("rescate", lambda: rescue.run(llm, rows, decided["rescue"] and not decided["paused"], now)),
             ("listas", lambda: playlists.run(rows, decided["playlists"]))]
    if now.astimezone(planner.LOCAL).weekday() == 6 and not fresh:
        tasks.append(("semana", lambda: weekly.write(llm, panel["dias"], rows, json.loads(rescue.FILE.read_text(encoding="utf-8")) if rescue.FILE.exists() else {}, now)))
    for name, task in tasks:  # cada cosa por su lado: un fallo no se lleva a las demás
        try:
            task()
        except Exception as exc:  # noqa: BLE001
            log.exception("Ha fallado «%s»: %s", name, type(exc).__name__)
            failed += 1
    return 1 if failed == len(tasks) else 0


if __name__ == "__main__":
    sys.exit(main())
