"""Editor jefe: cruza outliers, tendencias y noticias, y elige las ideas con más tirón."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .llm import LLM, LLMError, LLMUnavailable
from .outlier_finder import Outlier
from .state_store import StateStore
from .trends import Signal
from .story_memory import FAMILY, StoryMemory
from .themes import FAMILY_FIELDS, get_theme

log = logging.getLogger("temas")

_STR, _INT = {"type": "string"}, {"type": "integer"}
IDEAS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["ideas"],
    "properties": {"ideas": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "properties": {
            "field": {"type": "string", "description": "Campo temático, uno de los de la lista campos"},
            "topic": {"type": "string", "description": "Tema en 3 a 8 palabras"},
            "hook": {"type": "string", "description": "La pregunta o contradicción que obliga a quedarse"},
            "angle": {"type": "string", "description": "Qué se explica y cuál es la revelación final"},
            "why_now": _STR,
            "outlier_id": {"type": "integer", "description": "Número del vídeo en el que se apoya, o -1"},
            "signal_ids": {"type": "array", "items": _INT},
            "interest": {"type": "integer", "description": "De 1 a 10"},
        },
        "required": ["field", "topic", "hook", "angle", "why_now", "outlier_id", "signal_ids", "interest"],
    }}},
}

# Recursos que cansan enseguida: si uno sale en los últimos vídeos, sus ideas pasan al final de la lista.
MOTIFS = {
    "abuelos": r"\babuel[oa]s?\b",
    "objeto guardado": r"\b(caj[oó]n|caja|cajita|sobre|hucha|desv[aá]n|armario|c[oó]moda|ba[uú]l|libreta|nota|bolsillo)\b",
    "carta": r"\bcartas?\b",
    "perro": r"\bperr[oa]s?\b",
    "silla o plato vacío": r"\b(silla|plato|cubierto|hueco)\b",
}


def worn_out(text: str, stories: list[dict[str, str]], window: int = 5) -> bool:
    recent = " ".join(f"{s['titulo']} {s['giro']}" for s in stories[-window:])
    return any(re.search(p, text, re.I) and re.search(p, recent, re.I) for p in MOTIFS.values())


@dataclass
class Idea:
    topic: str
    hook: str = ""
    angle: str = ""
    why_now: str = ""
    field_name: str = ""
    interest: int = 0
    outlier: Outlier | None = None
    signals: list[Signal] = field(default_factory=list)

    @property
    def key(self) -> str:
        """Identificador para el historial: el vídeo de origen o el propio tema."""
        return self.outlier.video_id if self.outlier else f"idea:{self.topic}"

    @property
    def source_title(self) -> str:
        return self.outlier.title if self.outlier else self.topic


def ideas_from_outliers(outliers: list[Outlier]) -> list[Idea]:
    return [Idea(topic=o.title, outlier=o) for o in outliers]


def select_ideas(llm: LLM, cfg: dict[str, Any], outliers: list[Outlier], signals: list[Signal],
                 state: StateStore, results: list[dict[str, Any]] | None = None,
                 memory: StoryMemory | None = None, learned: list[dict[str, Any]] | None = None,
                 lessons: dict[str, Any] | None = None, excluded: list[str] | None = None) -> list[Idea]:
    """Ideas ordenadas por interés. Si el modelo falla, se sigue con los outliers por puntuación."""
    pool = outliers[:cfg["trends"]["max_outliers"]]
    recent_fields = [f for f in state.recent("field")[-3:] if f]
    theme = get_theme(cfg)
    # Los temas que el dueño ha apagado en el panel no se proponen, salvo que los apague casi todos.
    fields, stories = [f for f in theme.fields if f not in (excluded or [])], state.recent_stories()
    if len(fields) < 4:
        fields = theme.fields
    if memory:
        stories = memory.summaries()
        if set(FAMILY_FIELDS) <= set(theme.fields):
            fields = memory.fields(fields, FAMILY_FIELDS, learned=learned)
            log.info("Mundos de hoy: %s", ", ".join(fields))
    family_ok = not set(FAMILY_FIELDS) <= set(theme.fields) or any(f in FAMILY_FIELDS for f in fields)
    data = {
        "resultados_propios": results or [],
        "lecciones": lessons or {},
        "historias_ya_contadas": stories,
        "campos": fields,
        "protagonistas_familiares": "permitidos" if family_ok else "hoy NO: nada de madres, padres, hijos, hermanos ni abuelos",
        "campos_recientes": recent_fields,
        "videos_que_funcionan": [{"id": i, "titulo": o.title, "vistas": o.views, "score": o.score}
                                 for i, o in enumerate(pool)],
        "actualidad": [{"id": i, "tipo": s.kind, "titulo": s.title, "detalle": s.details, "busquedas": s.volume}
                       for i, s in enumerate(signals)],
        "temas_ya_tratados": [e["topic"] for e in state.entries if e["status"] != "rejected"][-60:],
    }
    system = theme.selector.format(channel=cfg["content"]["channel_name"], language=cfg["content"]["language"],
                           today=datetime.now(ZoneInfo(cfg["trends"]["timezone"])).strftime("%d/%m/%Y"),
                           count=cfg["trends"]["ideas"])
    payload = json.dumps(data, ensure_ascii=False).replace("<", "‹")
    try:
        answer = json.loads(llm.ask(system, [{"role": "user", "content": f"<datos>\n{payload}\n</datos>\n\nElige las ideas. Aplica las lecciones (salen de medir qué gusta en YouTube, TikTok e Instagram): repite los "
                                          "mecanismos que funcionan con historias nuevas, y que una idea de las propuestas pruebe algo de «probar»."}],
                                    IDEAS_SCHEMA))
        rows = sorted(answer["ideas"], key=lambda r: r["interest"], reverse=True)
        ideas = [Idea(topic=r["topic"], hook=r["hook"], angle=r["angle"], why_now=r["why_now"], field_name=r["field"], interest=r["interest"],
                      outlier=pool[r["outlier_id"]] if 0 <= r["outlier_id"] < len(pool) else None,
                      signals=[signals[i] for i in r["signal_ids"] if 0 <= i < len(signals)][:4]) for r in rows]
    except LLMUnavailable:
        raise
    except (LLMError, ValueError, KeyError, TypeError) as exc:
        log.warning("No se han podido elegir ideas (%s); se usan los outliers", exc)
        ideas = []
    ideas = [i for i in ideas if i.topic.strip() and not state.topic_seen(i.topic)]
    # Orden estable: primero las de campos que no se acaban de tocar, conservando la nota.
    ideas.sort(key=lambda i: (not family_ok and bool(FAMILY.search(f"{i.topic} {i.hook} {i.angle}")), cfg["content"]["theme"] == "emotivo" and worn_out(f"{i.topic} {i.hook} {i.angle}", stories),
                              i.field_name in recent_fields))
    for idea in ideas:
        log.info("Idea %d/10 | %s | %s | %s", idea.interest, idea.topic, idea.hook, idea.why_now)
    return ideas + ideas_from_outliers(outliers)
