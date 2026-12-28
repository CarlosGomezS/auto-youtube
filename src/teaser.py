"""El corto gancho: uno de los cortos de cada día cuenta el arranque de un largo ya publicado y manda a verlo entero.

No es un trozo cortado del largo: se escribe aparte. Solo se hace si el largo ya estará publicado cuando salga el corto."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import ROOT
from .planner import LOCAL
from .topic_selector import Idea

log = logging.getLogger("gancho")

FOLDER = ROOT / "guiones" / "ganchos"
MAX_AGE = timedelta(days=4)
ENDING = "La historia completa está en YouTube, en Un Minuto para Sentir."
BRIEF = """ESTE VÍDEO ES UN GANCHO, y esto manda sobre las normas de estructura y de final. Cuenta solo el ARRANQUE de la historia larga de \
<idea>, ya publicada: el gesto raro, lo que nadie entiende y el hallazgo que lo cambia todo. Párate justo ahí, en lo más intrigante. No \
cuentes ni insinúes la explicación ni el final, y no escribas ninguna invitación a verla: se añade sola. Que se entienda y emocione sin haber \
visto nada, sin nombres que no hagan falta. No inventes hechos que contradigan la historia larga. Los tres títulos describen el gesto raro \
(«Cada noche, mi madre encendía la luz de un piso vacío»): no empiezan por «Por qué», porque aquí no se responde, y no repiten el título largo."""


def _moment(text: str) -> datetime:
    return datetime.fromisoformat(text)


def choose(longs: list[dict[str, Any]], shorts: list[dict[str, Any]], moments: dict[str, str], now: datetime | None = None) -> dict[str, Any] | None:
    """El largo más reciente de los últimos días que aún no tiene gancho y que ya será público. Uno al día como mucho."""
    now = now or datetime.now(timezone.utc)
    done = [e for e in shorts if e.get("teaser_of") and e["status"] == "uploaded"]
    if any(_moment(e["date"]).astimezone(LOCAL).date() == now.astimezone(LOCAL).date() for e in done):
        return None
    used, out = {e["teaser_of"] for e in done}, min((_moment(t) for t in moments.values()), default=now)
    ready = [e for e in longs if e["status"] == "uploaded" and e.get("youtube_id") and not e.get("cancelled") and e.get("theme") == "novela" and e.get("text")
             and e["youtube_id"] not in used and out - MAX_AGE <= _moment((e.get("plan") or {}).get("youtube") or e["date"]) <= out]
    # Primero los que ya tienen el gancho escrito a mano; si no, el más reciente, que es el que YouTube está enseñando.
    return max(ready, key=lambda e: (prepared(e) is not None, _moment((e.get("plan") or {}).get("youtube") or e["date"])), default=None)


def prepared(long: dict[str, Any], folder: Path = FOLDER) -> tuple[Idea, dict[str, Any]] | None:
    """El gancho ya escrito y con las imágenes elegidas, si lo hay."""
    for path in sorted(folder.glob("*.json")):
        script = json.loads(path.read_text(encoding="utf-8"))
        if script.pop("de") in {long["title"], *(long.get("titulos") or [])}:
            script.pop("style", None)
            return Idea(topic=script["topic"], angle=script["original_angle"], why_now="Gancho del largo", field_name=script.pop("field", ""), interest=10), script
    return None


def write(generator: Any, long: dict[str, Any]) -> tuple[Idea, dict[str, Any]]:
    idea = Idea(topic=f"Arranque de «{long['title']}»", angle=f"Resumen de la historia larga, con su final, que NO se cuenta: {long['text']}",
                why_now="Gancho del largo", field_name=long.get("field") or "", interest=10)
    return idea, with_ending(generator.generate(idea, brief=BRIEF))


def with_ending(script: dict[str, Any]) -> dict[str, Any]:
    scenes = [*script["scenes"], {"narration": ENDING, "visual_query": script["scenes"][0]["visual_query"]}]
    return {**script, "scenes": scenes, "narration_script": " ".join(s["narration"].strip() for s in scenes), "visual_queries": [s["visual_query"] for s in scenes]}


def point_to(script: dict[str, Any], long: dict[str, Any]) -> dict[str, Any]:
    """La descripción dice qué largo hay que buscar."""
    return {**script, "description": f"Historia completa en YouTube, en Un Minuto para Sentir: «{long['title']}».\n\n{script['description']}"}
