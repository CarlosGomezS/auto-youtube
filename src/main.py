"""Orquestador: outlier -> guion -> vídeo -> subida -> historial."""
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

from .config import ROOT, ConfigError, load_config, require_env
from .llm import LLMUnavailable
from .logging_utils import redact, setup_logging
from .notifier import send_to_telegram
from .outlier_finder import Outlier, OutlierFinder, build_youtube_reader, fetch_transcript
from .quota import QuotaExceeded, QuotaTracker
from .script_generator import ScriptError, ScriptGenerator, UnsuitableTopic
from .state_store import StateStore, write_json

log = logging.getLogger("main")


def summarize(lines: list[str]) -> None:
    """Resumen visible en la página de la ejecución de GitHub Actions."""
    text = redact("\n".join(lines) + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text)
    log.info("Resumen:\n%s", text)


def choose_and_write(cfg: dict[str, Any], candidates: list[Outlier], state: StateStore) -> tuple[Outlier, dict[str, Any]] | None:
    """Prueba los mejores outliers por orden hasta obtener un guion apto."""
    generator = ScriptGenerator(cfg)
    for outlier in candidates[:cfg["script"]["max_candidates"]]:
        outlier.transcript = fetch_transcript(outlier.video_id, cfg["outliers"]["transcript_languages"])
        try:
            script = generator.generate(outlier)
        except UnsuitableTopic as exc:
            log.warning("Descartado '%s': %s", outlier.title, exc)
            state.add(video_id=outlier.video_id, source_title=outlier.title, topic=outlier.title, status="rejected")
            continue
        except ScriptError as exc:
            log.warning("Sin guion para '%s': %s", outlier.title, exc)
            continue
        if state.topic_seen(script["topic"]):
            log.info("El tema '%s' ya se trató; siguiente candidato", script["topic"])
            state.add(video_id=outlier.video_id, source_title=outlier.title, topic=script["topic"], status="rejected")
            continue
        return outlier, script
    return None


def run(cfg: dict[str, Any], output: Path) -> int:
    dry_run = cfg["dry_run"]
    form, opts = cfg["content"]["format"], cfg["upload"]
    log.info("Modo: %s | formato: %s | privacidad: %s", "DRY_RUN" if dry_run else "PRODUCCIÓN", form, opts["privacy_status"])
    state = StateStore(ROOT / cfg["state"]["processed_file"], cfg["state"]["topic_similarity"])
    quota = QuotaTracker(ROOT / cfg["state"]["quota_file"], cfg["quota"])
    needed = ["videos.insert"] + (["thumbnails.set"] if form == "long" else [])

    youtube_upload = None
    # El cron tiene varios intentos al día: solo trabaja si aún falta el vídeo de hoy.
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule"
    counted = ("uploaded", "dry_run") if dry_run else ("uploaded",)
    if (scheduled or not dry_run) and state.made_today(*counted) >= opts["max_per_day"]:
        summarize([f"### Nada que hacer: el vídeo de hoy ya está hecho (máximo diario: {opts['max_per_day']})"])
        return 0
    if not dry_run:
        if not quota.can_afford(*needed):
            raise QuotaExceeded("No queda cuota para subir; se aborta antes de gastar en guion y vídeo")
        # Se comprueba el acceso al principio: si el token ha caducado, mejor saberlo ya.
        from .uploader import build_body, build_uploader_client, upload_thumbnail, upload_video
        youtube_upload = build_uploader_client()

    finder = OutlierFinder(cfg, build_youtube_reader(require_env("YOUTUBE_API_KEY")), quota, state)
    candidates = finder.find()
    if not candidates:
        summarize(["### Hoy no hay ningún outlier que cumpla los filtros",
                   "Baja `min_views` o `min_subs_ratio`, o añade palabras clave en `config.yaml`."])
        return 0
    chosen = choose_and_write(cfg, candidates, state)
    if not chosen:
        summarize(["### Ningún candidato ha dado un guion válido. Revisa el registro."])
        return 1
    outlier, script = chosen
    # La transcripción ajena se usa solo en memoria: no se guarda en el artifact.
    write_json(output / "outlier.json", {k: v for k, v in outlier.to_dict().items() if k != "transcript"})
    write_json(output / "guion.json", script)

    from .video_builder import build_video
    workdir = Path(tempfile.mkdtemp(prefix="auto_youtube_"))
    try:
        built = build_video(script, cfg, output, workdir)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    lines = [f"### {script['title']}", "", f"- Outlier: [{outlier.title}]({outlier.url})",
             f"- Score **{outlier.score}** · {outlier.ratio_subs}x suscriptores · {outlier.ratio_median}x mediana",
             f"- Ángulo propio: {script['original_angle']}", f"- Duración: {built.seconds:.1f} s"]
    if dry_run:
        if cfg["state"]["remember_dry_runs"]:
            state.add(video_id=outlier.video_id, source_title=outlier.title, topic=script["topic"], status="dry_run")
        lines.append("- **DRY_RUN**: no se ha subido; descarga el MP4 en Artifacts")
    else:
        body = build_body(script, opts, built.credits)
        video_id = upload_video(youtube_upload, built.video, body, quota, opts["notify_subscribers"])
        # Se guarda antes que la miniatura: a partir de aquí el tema no puede repetirse.
        state.add(video_id=outlier.video_id, source_title=outlier.title, topic=script["topic"],
                  status="uploaded", youtube_id=video_id)
        if form == "long":
            upload_thumbnail(youtube_upload, video_id, built.thumbnail, quota)
        lines.append(f"- Subido ({opts['privacy_status']}): https://youtu.be/{video_id}")
    send_to_telegram(built.video, script, "Vídeo de prueba: no se ha subido a YouTube" if dry_run
                     else f"Subido a YouTube ({opts['privacy_status']}): https://youtu.be/{video_id}")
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
