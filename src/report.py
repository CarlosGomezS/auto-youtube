"""Informe diario: visitas públicas de cada vídeo, por tipo, y su evolución. Lo lee la revisión diaria."""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from . import learning, observe, planner, settings
from .config import ROOT, ConfigError, load_config, require_env
from .experiment import summarize_themes
from .llm import PROVIDERS, LLMError
from .logging_utils import setup_logging
from .outlier_finder import OutlierFinder, build_youtube_reader
from .quota import QuotaTracker
from .replicate import PENDING
from .state_store import StateStore, write_json

log = logging.getLogger("informe")
HISTORY = ROOT / "state" / "visitas.json"


def growth(video: str, today: str, views: int, history: dict[str, dict[str, int]]) -> int:
    """Visitas ganadas desde el último día anotado antes de hoy."""
    earlier = [day for day in sorted(history) if day < today and video in history[day]]
    return views - history[earlier[-1]][video] if earlier else views


def watched(rows: dict[str, list[dict]]) -> dict:
    """Lo que se observa además de los números."""
    panel = ROOT / "state" / "panel.json"
    channel = json.loads(panel.read_text(encoding="utf-8")).get("canal", {}).get("id") if panel.exists() else None
    names = {v.get("youtube_id"): v["title"] for videos in rows.values() for v in videos}
    said = observe.comments(build_youtube_reader(require_env("YOUTUBE_API_KEY")), channel) if channel else []
    return {"comentarios": [{"titulo": names[c["video"]], "comentario": c["comentario"], "me_gusta": c["me_gusta"]} for c in said if c["video"] in names],
            "titulos_cambiados": observe.retitled(), "decisiones_del_dueño": observe.owner_choices([v for videos in rows.values() for v in videos], settings.load())}


def learn(rows: dict[str, list[dict]], extra: dict | None = None) -> list[str]:
    """Puntúa los vídeos, saca las lecciones del día y las cuenta en el informe."""
    write_json(learning.RESULTS, {form: learning.score(videos) for form, videos in rows.items()})
    lines: list[str] = []
    for form, name in (("short", "Shorts"), ("long", "Vídeos largos")):
        videos = rows.get(form, [])
        lines += [f"## Aprendizaje: {name}", "", "| Vídeo | YouTube | TikTok | Instagram | Nota (0 = normal) |", "|---|---|---|---|---|"]
        for v in sorted(videos, key=lambda v: -(v["score"] if v["score"] is not None else -9))[:30]:
            seen = [str(int(v["networks"][n]["views"])) if v["networks"].get(n, {}).get("views") is not None else "·" for n in ("youtube", "tiktok", "instagram")]
            lines.append(f"| {v['title'].replace('|', '·')} | {' | '.join(seen)} | {'pronto' if v['score'] is None else v['score']} |")
        lines.append("")
    try:
        os.environ["VIDEO_FORMAT"] = "short"
        opts = load_config()["script"]
        llm = PROVIDERS[opts["provider"]](opts)
        for form, name in (("short", "Shorts"), ("long", "Vídeos largos")):
            found = learning.write_lessons(llm, form, {**(extra or {}), "comentarios": [c for c in (extra or {}).get("comentarios", []) if c["titulo"] in {v["title"] for v in rows.get(form, [])}]})
            if found:
                lines += [f"### Lecciones para los {name} ({found['videos']} vídeos con datos)", "", found["resumen"], ""]
                for key, label in (("repetir", "Repetir"), ("evitar", "Evitar"), ("probar", "Probar")):
                    lines += [f"**{label}**", "", *(f"- {x}" for x in found[key]), ""]
    except (LLMError, ConfigError) as exc:
        log.warning("Sin lecciones hoy: %s", exc)
    return lines


def main() -> int:
    setup_logging()
    today = datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
    if "--antes-de-crear" in sys.argv:  # el primer corto del día aprende antes de escribir, con el cupo de la IA recién renovado
        done = json.loads(learning.LESSONS.read_text(encoding="utf-8")) if learning.LESSONS.exists() else {}
        if (done.get("short") or {}).get("date") == today:
            log.info("Las lecciones de hoy ya están")
            return 0
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    current: dict[str, int] = {}
    history_rows: dict[str, list[dict]] = {}
    posts = learning.buffer_metrics()
    replicas = json.loads(PENDING.read_text(encoding="utf-8")) if PENDING.exists() else []
    aliases = {r["title"]: r["youtube_id"] for r in replicas}
    texts = {r["youtube_id"]: " ".join(s["narration"] for s in r["scenes"]) for r in replicas}
    lines = [f"# Informe del {today}", ""]
    for form, name in (("short", "Shorts"), ("long", "Vídeos largos")):
        os.environ["VIDEO_FORMAT"] = form
        cfg = load_config()
        state = StateStore(ROOT / cfg["state"]["processed_file"])
        quota = QuotaTracker(ROOT / cfg["state"]["quota_file"], cfg["quota"])
        rows = OutlierFinder(cfg, build_youtube_reader(require_env("YOUTUBE_API_KEY")), quota, state).own_results()
        current.update({r["id"]: r["vistas"] for r in rows})
        history_rows[form] = learning.gather(planner.full(form, state.entries), rows, posts if form == "short" else [], aliases)
        for video in history_rows[form]:
            video["text"] = video["text"] or texts.get(video["id"], "")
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
    lines += learn(history_rows, watched(history_rows))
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
