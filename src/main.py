"""Orquestador: outliers y actualidad -> idea -> guion -> vídeo -> subida -> historial."""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import learning
from .config import ROOT, ConfigError, apply_theme, load_config, require_env
from .distributor import share_everywhere
from .experiment import choose_theme, report
from .llm import LLMUnavailable
from .logging_utils import redact, setup_logging
from .notifier import send_to_telegram
from .long_script import LongScriptGenerator
from .music_maker import PALETTES
from .outlier_finder import OutlierFinder, build_youtube_reader, fetch_transcript
from .quota import QuotaExceeded, QuotaTracker
from .script_generator import ScriptError, ScriptGenerator, UnsuitableTopic
from .replicate import keep_pending
from .state_store import StateStore, write_json
from .themes import get_theme
from .story_memory import StoryMemory, sketch
from .topic_selector import Idea, select_ideas
from .trends import fetch_signals
from .variety import least_recent

log = logging.getLogger("main")


def summarize(lines: list[str]) -> None:
    """Resumen visible en la página de la ejecución de GitHub Actions."""
    text = redact("\n".join(lines) + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text)
    log.info("Resumen:\n%s", text)


def choose_and_write(cfg: dict[str, Any], generator: ScriptGenerator | LongScriptGenerator, ideas: list[Idea],
                     state: StateStore, style: str, memory: StoryMemory | None = None) -> tuple[Idea, dict[str, Any]] | None:
    """Prueba las mejores ideas por orden hasta obtener un guion apto."""
    for idea in ideas[:cfg["script"]["max_candidates"]]:
        if idea.outlier and idea.outlier.transcript is None:
            idea.outlier.transcript = fetch_transcript(idea.outlier.video_id, cfg["outliers"]["transcript_languages"])
        try:
            script = generator.generate(idea, style, memory.summaries() if memory else state.recent_stories())
        except UnsuitableTopic as exc:
            log.warning("Descartado '%s': %s", idea.topic, exc)
            state.add(video_id=idea.key, source_title=idea.source_title, topic=idea.topic, status="rejected")
            continue
        except ScriptError as exc:
            log.warning("Sin guion para '%s': %s", idea.topic, exc)
            continue
        if state.topic_seen(script["topic"]):
            log.info("El tema '%s' ya se trató; siguiente idea", script["topic"])
            state.add(video_id=idea.key, source_title=idea.source_title, topic=script["topic"], status="rejected")
            continue
        repeated = memory.repeats(script["narration_script"]) if memory and script.get("narration_script") else ""
        if repeated:
            log.warning("Se parece demasiado a «%s», ya contada; siguiente idea", repeated)
            continue
        return idea, script
    return None


def run(cfg: dict[str, Any], output: Path) -> int:
    dry_run = cfg["dry_run"]
    form, opts = cfg["content"]["format"], cfg["upload"]
    log.info("Modo: %s | formato: %s | privacidad: %s", "DRY_RUN" if dry_run else "PRODUCCIÓN", form, opts["privacy_status"])
    state = StateStore(ROOT / cfg["state"]["processed_file"], cfg["state"]["topic_similarity"])
    quota = QuotaTracker(ROOT / cfg["state"]["quota_file"], cfg["quota"])
    needed = ["videos.insert"] + (["thumbnails.set"] if form == "long" else [])

    youtube_upload = None
    # El cron tiene varios intentos al día: solo trabaja si aún falta algún vídeo de hoy.
    # Un lanzamiento manual es una orden expresa: no se le aplica el máximo.
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule"
    counted = ("uploaded", "dry_run") if dry_run else ("uploaded",)
    if scheduled and state.made_today(*counted) >= opts["max_per_day"]:
        summarize([f"### Nada que hacer: los vídeos de hoy ya están hechos (máximo diario: {opts['max_per_day']})"])
        return 0
    if not dry_run:
        if not quota.can_afford(*needed):
            raise QuotaExceeded("No queda cuota para subir; se aborta antes de gastar en guion y vídeo")
        # Se comprueba el acceso al principio: si el token ha caducado, mejor saberlo ya.
        from .uploader import build_body, build_uploader_client, upload_thumbnail, upload_video
        youtube_upload = build_uploader_client()

    finder = OutlierFinder(cfg, build_youtube_reader(require_env("YOUTUBE_API_KEY")), quota, state)
    results = finder.own_results()
    published_themes = [e.get("theme") or cfg["content"]["theme"] for e in state.entries if e["status"] == "uploaded"]
    if cfg["experiment"]["enabled"]:
        theme, reason = choose_theme(cfg["experiment"], results, published_themes)
        apply_theme(cfg, theme)
        log.info("Tipo de vídeo: %s (%s)", theme, reason)
    try:
        candidates = finder.find()
    except QuotaExceeded as exc:  # las historias se inventan: sin búsquedas también se puede trabajar
        if not cfg["upload"]["works_without_search"]:
            raise
        log.warning("%s: se eligen las ideas sin mirar otros vídeos", exc)
        candidates = []
    signals = fetch_signals(cfg["trends"])
    if not candidates and not signals and not cfg["upload"]["works_without_search"]:
        summarize(["### Hoy no hay ningún tema que cumpla los filtros",
                   "Baja `min_views` o `min_subs_ratio`, o añade palabras clave en `config.yaml`."])
        return 0
    generator = LongScriptGenerator(cfg) if form == "long" else ScriptGenerator(cfg)
    learned = learning.load(form)
    generator.lessons = learning.lessons_for(form)
    learning.remember_trends(form, candidates)
    style = learning.choose(list(get_theme(cfg).styles), "style", learned, state.recent("style"), least_recent)
    voice = least_recent(cfg["voice"]["edge_voices"], state.recent("voice"))
    cfg["voice"]["edge_voice"] = voice
    sound = learning.choose(cfg["music"].get("palettes") or list(PALETTES), "sound", learned, state.recent("sound"), least_recent)
    cfg["music"]["palette"], cfg["visuals"]["avoid"] = sound, state.recent_clips()
    log.info("Estilo: %s | voz: %s | música: %s", style, voice, sound)
    memory = StoryMemory([ROOT / p for p in cfg["state"]["memory_files"]])
    generator.memory = memory
    ideas = select_ideas(generator.llm, cfg, candidates, signals, state,
                         [r for r in results if r["tipo"] == cfg["content"]["theme"]][:25], memory, learned, generator.lessons)
    chosen = choose_and_write(cfg, generator, ideas, state, style, memory)
    if not chosen:
        summarize(["### Ninguna idea ha dado un guion válido. Revisa el registro."])
        return 1
    idea, script = chosen
    # La transcripción ajena se usa solo en memoria: no se guarda en el artifact.
    origin = {k: v for k, v in idea.outlier.to_dict().items() if k != "transcript"} if idea.outlier else None
    write_json(output / "tema.json", {"tema": idea.topic, "gancho": idea.hook, "angulo": idea.angle, "por_que_ahora": idea.why_now,
                                      "interes": idea.interest, "actualidad": [s.title for s in idea.signals], "outlier": origin})
    write_json(output / "guion.json", script)

    if form == "long":
        from .long_builder import build_long_video as build_video
    else:
        from .video_builder import build_video
    workdir = Path(tempfile.mkdtemp(prefix="auto_youtube_"))
    try:
        built = build_video(script, cfg, output, workdir)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    lines = [f"### {script['title']}", "", f"- Tipo: **{cfg['content']['theme']}** · Tema: {idea.topic}", f"- Por qué ahora: {idea.why_now or 'mejor puntuación'}"]
    if idea.outlier:
        o = idea.outlier
        lines.append(f"- Outlier: [{o.title}]({o.url}) · score **{o.score}** · {o.ratio_subs}x suscriptores · {o.ratio_median}x mediana")
    lines += [f"- Actualidad: {s.title}" for s in idea.signals]
    lines += [f"- Ángulo propio: {script['original_angle']}", f"- Duración: {built.seconds:.1f} s"]
    details = {"theme": cfg["content"]["theme"], "title": script["title"], "field": idea.field_name, "style": style, "voice": voice,
               "twist": script["original_angle"][:300], "clips": built.clips, "sound": sound}
    if form == "long":
        details["text"] = " / ".join(f"{c['title']}: {c['summary']}" for c in script["chapters"])[:2500]
        details["stories"] = [{"title": c["title"], "plot": c["summary"][:300], "sketch": sketch(" ".join(c["paragraphs"]))}
                              for c in script["chapters"]]
    else:
        details["sketch"], details["text"] = sketch(script["narration_script"]), script["narration_script"]
    if dry_run:
        if cfg["state"]["remember_dry_runs"]:
            state.add(video_id=idea.key, source_title=idea.source_title, topic=script["topic"],
                      status="dry_run", **details)
        lines.append("- **DRY_RUN**: no se ha subido; descarga el MP4 en Artifacts")
    else:
        body = build_body(script, opts, built.credits)
        notify = opts["notify_subscribers"] and state.made_today("uploaded") == 0  # un solo aviso al día
        video_id = upload_video(youtube_upload, built.video, body, quota, notify)
        # Se guarda antes que la miniatura: a partir de aquí el tema no puede repetirse.
        state.add(video_id=idea.key, source_title=idea.source_title, topic=script["topic"],
                  status="uploaded", youtube_id=video_id, **details)
        if form == "long":
            upload_thumbnail(youtube_upload, video_id, built.thumbnail, quota)
        if form == "short" and opts["privacy_status"] == "public":
            networks = share_everywhere(built.video, script, cfg["social"])
            if os.environ.get("BUFFER_API_KEY", "").strip():
                keep_pending(built.video, script, video_id, networks, cfg["social"]["services"])
            lines.append(f"- Otras redes: {', '.join(networks) or 'ninguna'}")
        lines.append(f"- Subido ({opts['privacy_status']}): https://youtu.be/{video_id}")
    send_to_telegram(built.video, script, "Vídeo de prueba: no se ha subido a YouTube" if dry_run
                     else f"Subido a YouTube ({opts['privacy_status']}): https://youtu.be/{video_id}")
    if cfg["experiment"]["enabled"]:
        lines += report(cfg["experiment"], results)
    lines.append(f"- Cuota usada hoy: {quota.summary()}")
    summarize(lines)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera y sube el vídeo del día")
    parser.add_argument("--config", default=None, help="ruta de config.yaml")
    parser.add_argument("--output", default=str(ROOT / "output"), help="carpeta de resultados")
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    setup_logging(output / "ejecucion.log")
    try:
        return run(load_config(args.config), output)
    except (ConfigError, QuotaExceeded, LLMUnavailable) as exc:
        log.error("%s", exc)
        summarize([f"### Abortado: {exc}"])
        return 1
    except Exception as exc:
        log.exception("Fallo inesperado")
        summarize([f"### Fallo: {type(exc).__name__}", "", str(exc)[:300], "", "Detalle en `ejecucion.log`, dentro de Artifacts."])
        return 1


if __name__ == "__main__":
    sys.exit(main())
