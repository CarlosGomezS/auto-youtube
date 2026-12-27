"""Informe diario: visitas públicas de cada vídeo, por tipo, y su evolución. Lo lee la revisión diaria."""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import ROOT, load_config, require_env
from .experiment import summarize_themes
from .logging_utils import setup_logging
from .outlier_finder import OutlierFinder, build_youtube_reader
from .quota import QuotaTracker
from .state_store import StateStore, write_json

log = logging.getLogger("informe")
HISTORY = ROOT / "state" / "visitas.json"


def growth(video: str, today: str, views: int, history: dict[str, dict[str, int]]) -> int:
    """Visitas ganadas desde el último día anotado antes de hoy."""
    earlier = [day for day in sorted(history) if day < today and video in history[day]]
    return views - history[earlier[-1]][video] if earlier else views


def main() -> int:
    setup_logging()
    today = datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    current: dict[str, int] = {}
    lines = [f"# Informe del {today}", ""]
    for form, name in (("short", "Shorts"), ("long", "Vídeos largos")):
        os.environ["VIDEO_FORMAT"] = form
        cfg = load_config()
        state = StateStore(ROOT / cfg["state"]["processed_file"])
        quota = QuotaTracker(ROOT / cfg["state"]["quota_file"], cfg["quota"])
        rows = OutlierFinder(cfg, build_youtube_reader(require_env("YOUTUBE_API_KEY")), quota, state).own_results()
        current.update({r["id"]: r["vistas"] for r in rows})
        opts = cfg["experiment"]
        kinds = list(dict.fromkeys([*opts["themes"], *(r["tipo"] for r in rows)]))
        table = summarize_themes(kinds, rows, opts["min_days"])
        lines += [f"## {name}", "", "| Tipo | Publicados | Con datos | Mediana de vistas |", "|---|---|---|---|"]
        lines += [f"| {k} | {v['publicados']} | {v['maduros']} | {v['mediana']:.0f} |"
                  for k, v in sorted(table.items(), key=lambda i: -i[1]["mediana"])]
        lines += ["", "| Vídeo | Tipo | Días | Vistas | Desde ayer | Me gusta |", "|---|---|---|---|---|---|"]
        for r in sorted(rows, key=lambda r: -r["vistas"])[:40]:
            title = r["titulo"].replace("|", "·")
            lines.append(f"| [{title}](https://youtu.be/{r['id']}) | {r['tipo']} | {r['dias']} | {r['vistas']} | "
                         f"+{growth(r['id'], today, r['vistas'], history)} | {r['me_gusta']} |")
        lines.append("")
    history[today] = current
    write_json(HISTORY, dict(sorted(history.items())[-60:]))
    text = "\n".join(lines) + "\n"
    (ROOT / "INFORME.md").write_text(text, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text)
    log.info("%s", text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
