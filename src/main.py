"""Orquestador: outliers y actualidad -> idea -> guion -> vídeo -> subida -> historial."""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import changes, learning, order_writer, orders, pieces, planner, settings, upload_queue, workshop
from .config import ROOT, ConfigError, apply_theme, load_config, require_env
from .distributor import share_everywhere
from .experiment import choose_theme, report
from .llm import LLMUnavailable
from .logging_utils import redact, setup_logging
from .notifier import send_to_telegram
from .long_script import LongScriptGenerator
from .novel_script import NovelScriptGenerator
from .music_maker import PALETTES
from .outlier_finder import OutlierFinder, build_youtube_reader, fetch_transcript
from .quota import QuotaExceeded, QuotaTracker
from .script_generator import ScriptError, ScriptGenerator, UnsuitableTopic, finalize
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


def all_dolls(script: dict[str, Any]) -> bool:
    """Si todas las escenas son clips animados propios: ni una foto ni un dibujo quieto."""
    rows = [s.get("clips") or [] for s in script["scenes"]] if "scenes" in script else [c for chapter in script["chapters"] for c in (chapter.get("clips") or [[]])]
    return bool(rows) and all(row and all(c.startswith("d:") and c.endswith(".mp4") for c in row) for row in rows)


def ready_script(state: StateStore, folder: str = "guiones", only_dolls: bool = False) -> tuple[Idea, dict[str, Any]] | None:
    """Una historia ya escrita y revisada en guiones/, si queda alguna sin usar. Va antes que las que se inventan solas."""
    used = {e.get("title") for e in changes.apply(state.entries) if e["status"] not in ("rejected", "dry_run") and (e.get("deleted") or not e.get("cancelled"))}
    rehearsal = os.environ.get("GUION", "").strip()  # ensayar una concreta, sin subirla
    for path in sorted((ROOT / folder).glob("*.json")):
        if rehearsal and path.stem != rehearsal:
            continue
        try:
            script = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            log.warning("%s no se puede leer: %s", path.name, exc)
            continue
        if script.get("title") not in used:
            errors = workshop.check(script, "short" if "scenes" in script else "long")
            if errors:  # mejor otra historia que un vídeo mal hecho
                log.warning("%s no está bien y se salta: %s", path.name, "; ".join(errors[:5]))
                continue
            if only_dolls and not all_dolls(script):
                log.warning("%s se salta: no está hecha entera con muñecos animados", path.name)
                continue
            log.info("Historia ya escrita: %s", path.name)
            return Idea(topic=script["topic"], angle=script["original_angle"], why_now="Historia preparada", field_name=script.pop("field", ""), interest=10), script
    return None


def find_video(video: str) -> dict[str, Any] | None:
    """Un vídeo del canal, corto o largo, por su identificador."""
    for name in dict.fromkeys(planner.STATE.values()):
        for e in json.loads(name.read_text(encoding="utf-8"))["entries"] if name.exists() else []:
            if video in (e.get("youtube_id"), e["video_hash"]) and e.get("title"):
                if not e.get("text"):
                    replicas = ROOT / "state" / "replicas.json"
                    found = [r for r in json.loads(replicas.read_text(encoding="utf-8")) if r["youtube_id"] == video] if replicas.exists() else []
                    e = {**e, "text": " ".join(s["narration"] for r in found for s in r["scenes"])}
                return e
    return None


def story_details(script: dict[str, Any], form: str) -> dict[str, Any]:
    """Lo que hay que recordar de la historia para no repetirla y para aprender de ella."""
    if form == "long" and script.get("world"):  # una sola historia
        plot = " ".join(c["summary"] for c in script["chapters"])
        return {"text": plot[:2500], "stories": [{"title": script["title"], "plot": plot[:900], "sketch": sketch(" ".join(p for c in script["chapters"] for p in c["paragraphs"]))}]}
    if form == "long":
        return {"text": " / ".join(f"{c['title']}: {c['summary']}" for c in script["chapters"])[:2500],
                "stories": [{"title": c["title"], "plot": c["summary"][:300], "sketch": sketch(" ".join(c["paragraphs"]))} for c in script["chapters"]]}
    return {"sketch": sketch(script["narration_script"]), "text": script["narration_script"]}


def point_to_long(description: str, entries: list[dict[str, Any]], moment: str) -> str:
    """La descripción de un corto con la historia larga más reciente que ya se pueda ver cuando salga. Sin ninguna, se queda igual."""
    at = datetime.fromisoformat(moment) if moment else datetime.now(timezone.utc)
    ready = []
    for entry in entries:
        if entry.get("status") != "uploaded" or not entry.get("youtube_id") or entry.get("cancelled"):
            continue
        out = datetime.fromisoformat((entry.get("plan") or {}).get("youtube") or entry["date"])
        if at - timedelta(days=7) <= out <= at:
            ready.append((out, entry))
    if not ready:
        return description
    long = max(ready, key=lambda pair: pair[0])[1]
    line = f"▶ Si te ha gustado, tienes una historia larga en el canal: «{long['title']}» https://youtu.be/{long['youtube_id']}"
    body, _, last = description.rstrip().rpartition("\n")
    return f"{body.rstrip()}\n\n{line}\n\n{last}" if body and last.startswith("#") else f"{description.rstrip()}\n\n{line}"


def publish(cfg: dict[str, Any], state: StateStore, quota: QuotaTracker, client: Any, video: Path, thumbnail: Path, script: dict[str, Any],
            entry: dict[str, Any], moments: dict[str, str], networks: list[str], credits: list[str], lines: list[str]) -> str:
    """Sube a YouTube (o a la cola, si hoy no admite más) y reparte en las demás redes. Devuelve el identificador de YouTube, o ''."""
    from .uploader import UploadLimit, build_body, upload_thumbnail, upload_video
    form, opts, now = cfg["content"]["format"], cfg["upload"], datetime.now(timezone.utc)
    video_id, waiting = "", False
    if "youtube" in networks:
        shown = script if form == "long" else {**script, "description": point_to_long(script["description"], planner._entries("long"), moments.get("youtube", ""))}
        body = build_body(shown, opts, credits, moments.get("youtube", ""))
        try:
            video_id = upload_video(client, video, body, quota, opts["notify_subscribers"] and form == "long" and state.made_today("uploaded") == 0)  # un aviso al día, y para el largo
        except UploadLimit as exc:
            log.warning("%s: el vídeo queda en la cola y se sube solo cuando haya hueco", exc)
            waiting = True
    posts: dict[str, str] = {}
    plan = moments or {n: now.isoformat(timespec="seconds") for n in networks}
    # Se guarda antes que nada más: a partir de aquí el tema no puede repetirse. `plan` y `posts` se completan después.
    state.add(**entry, status="uploaded", youtube_id=video_id or None, plan=plan, posts=posts)
    name = video_id or state.entries[-1]["video_hash"]
    if waiting:
        upload_queue.add(name, form, video, thumbnail if form == "long" else None, body, plan["youtube"])
        lines.append("- YouTube: en la cola, porque hoy no admite más vídeos")
    elif video_id:
        if form == "long" or script.get("cover_ms"):
            upload_thumbnail(client, video_id, thumbnail, quota)
        lines.append(f"- YouTube: https://youtu.be/{video_id}" + (f" (programado: {moments['youtube']})" if moments.get("youtube") else ""))
    others = [n for n in networks if n in cfg["social"]["services"]]
    if form == "short" and others and opts["privacy_status"] == "public":
        shared = share_everywhere(video, script, {**cfg["social"], "services": others}, moments, posts)
        state.save()
        if os.environ.get("BUFFER_API_KEY", "").strip():
            keep_pending(video, script, name, shared, others)
        lines.append(f"- Otras redes: {', '.join(shared) or 'ninguna'}")
    return video_id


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
    decided = settings.load()
    now, moments = datetime.now(timezone.utc), {}
    order = None if dry_run else orders.pending(decided, state.entries, form)  # lo pedido desde la app va primero
    if scheduled and not order and planner.made_today(state.entries, now, ("uploaded", "dry_run") if dry_run else ("uploaded",)) >= settings.per_day(decided, form):
        summarize(["### Nada que hacer: los vídeos de hoy ya están hechos, o el panel está en pausa"])
        return 0
    if scheduled or os.environ.get("CUANDO") == "programado":
        moments = planner.plan(form, decided, planner.full(form, state.entries), now, extra=bool(order))
        if not moments:
            summarize(["### Nada que hacer: ya está todo programado para hoy y mañana"])
            return 0
        log.info("Saldrá: %s", ", ".join(f"{n} {datetime.fromisoformat(t).astimezone(planner.LOCAL):%d/%m %H:%M}" for n, t in moments.items()))
        networks_wanted = list(moments)
    else:  # lanzamiento manual: sale en cuanto esté, en las redes que tienen algún vídeo al día
        networks_wanted = [n for n, c in decided["count"][form].items() if c] or ["youtube"]
    on_youtube = "youtube" in networks_wanted
    if not dry_run:
        if on_youtube and not quota.can_afford(*needed):
            raise QuotaExceeded("No queda cuota para subir; se aborta antes de gastar en guion y vídeo")
        # Se comprueba el acceso al principio: si el token ha caducado, mejor saberlo ya.
        from .uploader import build_uploader_client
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
    generator = ScriptGenerator(cfg) if form == "short" else NovelScriptGenerator(cfg) if cfg["sleep"].get("novel") else LongScriptGenerator(cfg)
    learned = learning.load(form)
    generator.lessons = learning.lessons_for(form)
    if generator.lessons:
        generator.lessons = {**generator.lessons, "papel_de_este_video": learning.role(planner.made_today(state.entries, now))}
    if decided["notes"]:
        generator.lessons = {**generator.lessons, "indicaciones_del_dueño_del_canal": decided["notes"]}
    learning.remember_trends(form, candidates)
    style = learning.choose(list(get_theme(cfg).styles), "style", learned, state.recent("style"), least_recent)
    voice = least_recent(cfg["voice"]["edge_voices"], state.recent("voice"))
    cfg["voice"]["edge_voice"] = voice
    sound = learning.choose(cfg["music"].get("palettes") or list(PALETTES), "sound", learned, state.recent("sound"), least_recent)
    cfg["music"]["palette"], cfg["visuals"]["avoid"] = sound, state.recent_clips()
    log.info("Estilo: %s | voz: %s | música: %s", style, voice, sound)
    memory = StoryMemory([ROOT / p for p in cfg["state"]["memory_files"]])
    generator.memory = memory
    source = find_video(order["like"]) if order and order["like"] else None
    only_text = os.environ.get("SOLO_GUION") == "true"  # Gemini escribe varias y se elige una: ni voz, ni vídeo, ni subida
    if only_text and os.environ.get("NOTA", "").strip():
        generator.lessons = {**(generator.lessons or {}), "indicaciones_del_dueño_del_canal": os.environ["NOTA"].strip()[:600]}
    written = ready_script(state, "guiones" if form == "long" else "guiones/cortos", opts.get("only_dolls", False)) if not order and not only_text else None
    if opts.get("only_dolls") and not written and not only_text:
        log.info("No hay ningún vídeo de muñecos preparado: no se publica nada")
        summarize(["### Nada que hacer: no hay ningún vídeo de muñecos preparado, y no se publican de otro tipo"])
        return 0
    if written:
        ideas, style = [], written[1].pop("style", style)
        if form == "short":
            written = written[0], finalize(written[1], cfg["upload"].get("description_footer") or "")
    elif order:
        log.info("Pedido de la app: %s", f"otro como «{source['title']}»" if source else order["idea"])
        if source and source.get("style") in get_theme(cfg).styles:
            style = source["style"]
        ideas = order_writer.ideas_for(generator.llm, cfg, order, source, memory.summaries())
    else:
        ideas = select_ideas(generator.llm, cfg, candidates, signals, state,
                             [r for r in results if r["tipo"] == cfg["content"]["theme"]][:25], memory, learned, generator.lessons, decided["excluded"])
    if only_text:
        for idea in ideas[:3]:
            found = choose_and_write(cfg, generator, [idea], state, style, memory)
            if found:
                print("GUION " + json.dumps({**found[1], "field": found[0].field_name, "style": style}, ensure_ascii=False), flush=True)
        return 0
    chosen = written or choose_and_write(cfg, generator, ideas, state, style, memory)
    if not chosen:
        if order:
            orders.give_up(order, state)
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
               "twist": script["original_angle"][:300], "clips": built.clips, "sound": sound,
               **({"order": order["id"]} if order else {"order": "extra"} if script.get("extra") else {}), **({"like": order["like"]} if source else {})}
    details |= story_details(script, form)
    if script.get("apuesta"):
        details["apuesta"] = script["apuesta"]
    if form == "long":  # si no arranca, se prueban los otros dos sin que nadie tenga que hacer nada
        details["titulos"] = script["title_variants"][:3]
    if dry_run:
        if cfg["state"]["remember_dry_runs"]:
            state.add(video_id=idea.key, source_title=idea.source_title, topic=script["topic"],
                      status="dry_run", **details)
        lines.append("- **DRY_RUN**: no se ha subido; descarga el MP4 en Artifacts")
    else:
        video_id = publish(cfg, state, quota, youtube_upload, built.video, built.thumbnail, script,
                           {"video_id": idea.key, "source_title": idea.source_title, "topic": script["topic"], **details}, moments, networks_wanted, built.credits, lines)
        if form == "long" and any(decided["pieces"].values()):
            lines.append(f"- Historias guardadas para TikTok e Instagram: {pieces.keep(video_id or state.entries[-1]['video_hash'], idea.field_name, sound, output / 'trozos.zip')}")
    send_to_telegram(built.video, script, "Vídeo de prueba: no se ha subido a YouTube" if dry_run
                     else f"Vídeo creado: https://youtu.be/{video_id}")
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
