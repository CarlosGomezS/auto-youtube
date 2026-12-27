"""Lleva a Instagram y TikTok los Shorts que se publicaron en YouTube antes de conectar esas cuentas.

Los archivos originales no se conservan, así que se vuelve a montar cada historia con la voz del canal. Uno por ejecución:
publicar de golpe en cuentas recién creadas parece spam.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path

from . import vault
from .config import ROOT, apply_theme, load_config
from .distributor import ready_services, share_everywhere
from .logging_utils import setup_logging
from .media import MediaError
from .music_maker import PALETTES
from .narrator import NarratorUnavailable
from .state_store import write_json
from .video_builder import build_video

log = logging.getLogger("replicas")
PENDING = ROOT / "state" / "replicas.json"


def keep_pending(video: Path, script: dict, youtube_id: str, done: list[str], services: list[str]) -> None:
    """Un Short recién publicado en YouTube que no ha llegado a todas las redes: se guarda para reintentarlo tal cual."""
    if set(services) <= set(done):
        return
    url = vault.save(video, youtube_id)
    if url:
        items = json.loads(PENDING.read_text(encoding="utf-8")) if PENDING.exists() else []
        items.append({"youtube_id": youtube_id, "title": script["title"], "description": script["description"],
                      "scenes": script["scenes"], "done": done, "file": url})
        write_json(PENDING, items)


def main() -> int:
    """Hace tantos como diga CUANTOS (uno por defecto). Para tras dos fallos seguidos o si se acaba el cupo de voz."""
    setup_logging()
    failures = done = 0
    for _ in range(int(os.environ.get("CUANTOS") or 1)):
        try:
            shared = replicate_next()
        except NarratorUnavailable as exc:
            log.error("%s: el resto sale en los próximos turnos", exc)
            failures += 1
            break
        except MediaError as exc:
            log.error("No se ha podido montar: %s", exc)
            shared = []
        if shared is None:
            break
        failures = 0 if shared else failures + 1
        done += bool(shared)
        if failures >= 2:
            break
    log.info("Tanda terminada: %d Shorts llevados", done)
    return 1 if failures and not done else 0


def replicate_next() -> list[str] | None:
    """Redes en las que se ha publicado el siguiente de la lista; None si no queda ninguno."""
    items = json.loads(PENDING.read_text(encoding="utf-8")) if PENDING.exists() else []
    cfg = load_config()
    cfg_services = list(cfg["social"]["services"])
    ready = ready_services(cfg["social"])
    index = next((i for i, item in enumerate(items) if set(ready) - set(item["done"])), None)
    if index is None:
        log.info("No queda ningún Short por llevar a otras redes")
        return None
    item = items[index]
    log.info("Short: %s", item["title"])
    cfg["social"]["services"] = missing = [s for s in ready if s not in item["done"]]
    log.info("Falta en: %s", ", ".join(missing))
    output = ROOT / "output"
    output.mkdir(exist_ok=True)
    if item.get("file"):
        log.info("Se usa el vídeo ya creado: no gasta voz")
        video, script = vault.load(item["file"], output / "guardado.mp4"), item
    else:
        apply_theme(cfg, "emotivo")
        cfg["music"]["palette"] = list(PALETTES)[index % len(PALETTES)]
        script = {**item, "description": f"{item['description']}\n\nRelato de ficción.",
                  "thumbnail_text": " ".join(item["title"].split()[:3])}
        workdir = Path(tempfile.mkdtemp(prefix="replica_"))
        try:
            video = build_video(script, cfg, output, workdir).video
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
    shared = share_everywhere(video, script, cfg["social"])
    item["done"] += shared
    if set(cfg_services) - set(item["done"]):
        if not item.get("file"):
            item["file"], item["description"] = vault.save(video, item["youtube_id"]), script["description"]
    elif item.get("file"):
        vault.remove(item.pop("file"))
    write_json(PENDING, items)
    log.info("Publicado en: %s. Quedan %d", ", ".join(shared) or "ninguna red",
             sum(bool(set(ready) - set(i["done"])) for i in items))
    return shared


if __name__ == "__main__":
    sys.exit(main())
