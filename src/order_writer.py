"""Convierte un pedido de la app en ideas para el guionista."""
from __future__ import annotations

import json
import logging
from typing import Any

from .llm import LLMError, LLMUnavailable
from .themes import get_theme
from .topic_selector import IDEAS_SCHEMA, Idea

log = logging.getLogger("pedidos")

LIKE = """Este vídeo del canal ha gustado mucho. Propón 3 ideas NUEVAS que emocionen por el mismo motivo: el mismo tipo de sentimiento, \
de intriga y de giro. Cambia todo lo demás: personajes, oficio, lugar, objeto y desenlace. Nadie debe notar que es la misma historia."""
TOLD = """El dueño del canal ha pedido esta historia. Propón 3 maneras distintas de contarla. Respeta lo que pide (personajes, lugar, \
relación, final si lo dice) y pon tú la intriga, los detalles concretos y el giro emotivo. Si pide algo que tus normas no permiten, \
quédate con el sentimiento y cuéntalo con una historia inventada que sí las cumpla."""


def ideas_for(llm: Any, cfg: dict[str, Any], order: dict[str, str], source: dict[str, Any] | None,
              stories: list[dict[str, str]]) -> list[Idea]:
    theme = get_theme(cfg)
    if source:
        wanted, request = {"titulo": source.get("title"), "tema": source.get("field"), "giro": source.get("twist"), "texto": (source.get("text") or "")[:2500]}, LIKE
    else:
        wanted, request = {"peticion": order["idea"]}, TOLD
    data = {"pedido": wanted, "historias_ya_contadas": stories, "campos": theme.fields}
    system = theme.selector.format(channel=cfg["content"]["channel_name"], language=cfg["content"]["language"], today="hoy", count=3)
    payload = json.dumps(data, ensure_ascii=False).replace("<", "‹")
    try:
        rows = json.loads(llm.ask(system, [{"role": "user", "content": f"<datos>\n{payload}\n</datos>\n\n{request}"}], IDEAS_SCHEMA))["ideas"]
        ideas = [Idea(topic=r["topic"], hook=r["hook"], angle=r["angle"], why_now="Pedido desde la app", field_name=r["field"], interest=r["interest"])
                 for r in rows if r["topic"].strip()]
    except LLMUnavailable:
        raise
    except (LLMError, ValueError, KeyError, TypeError) as exc:
        log.warning("No se han podido preparar ideas para el pedido: %s", exc)
        ideas = []
    if not ideas and order["idea"]:
        ideas = [Idea(topic=order["idea"][:80], angle=order["idea"], why_now="Pedido desde la app")]
    return ideas
