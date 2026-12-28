"""Todo lo que se puede observar de un vídeo y de su público, para que el aprendizaje no se quede en las visitas.

- Rasgos medibles: cómo es el título, cómo empieza, quién protagoniza, cuánto dura, a qué hora y qué día sale.
- Lo que dice la gente en los comentarios.
- Si cambiar un título ha servido.
- Lo que decide el dueño: qué pide repetir, qué cancela, qué título cambia y qué temas apaga.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from . import changes
from .config import ROOT

log = logging.getLogger("observar")

STATE = ROOT / "state"
TRAITS = ("mecanismo", "titulo", "titulo_largo", "arranque", "protagonista", "duracion", "hora", "dia")
WHO = (("madres", r"\bmadres?\b|\bmam[aá]\b"), ("padres", r"\bpadres?\b|\bpap[aá]\b"), ("abuelos", r"\babuel[oa]s?\b"), ("hermanos", r"\bherman[oa]s?\b"),
       ("hijos", r"\bhij[oa]s?\b"), ("parejas", r"\bmarido\b|\bmujer\b|\bespos[oa]\b|\bnovi[oa]\b|\benamorad"), ("vecinos", r"\bvecin[oa]s?\b"),
       ("animales", r"\bperr[oa]s?\b|\bgat[oa]s?\b|\bcaballo\b"), ("un oficio", r"\brelojero|\bpanader|\bfarero|\bmaestr|\btaxista|\benfermer|\bconductor|\bcarter|\bzapater|\bcostur|\bpescador|\bmarin"))


def _read(name: str, default: Any) -> Any:
    path = STATE / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def title_kind(title: str) -> str:
    text = title.lower().lstrip("¿¡«\" ")
    for start, name in (("por qué", "empieza por «Por qué»"), ("lo que", "empieza por «Lo que»"), ("el secreto", "empieza por «El secreto»"),
                        ("historias", "colección de historias"), ("cuando", "empieza por «Cuando»")):
        if text.startswith(start):
            return name
    if "?" in title:
        return "es una pregunta"
    return "nombra a una persona o un objeto" if re.match(r"(el|la|los|las|un|una|mi|su)\b", text) else "otro comienzo"


def opening(text: str) -> str:
    first = re.split(r"(?<=[.!?…])\s", text.strip())[0]
    low = first.lower()
    if "?" in first:
        return "una pregunta"
    if re.search(r"\bcada (noche|mañana|día|tarde|domingo|año|semana|invierno|verano)\b|\btodos los\b|\btodas las\b|\bsiempre\b", low):
        return "una costumbre extraña"
    if re.search(r"\b(encontr|descubr|apareci|abrí\b|abri[oó]\b|hall)", low):
        return "un hallazgo"
    if re.search(r"\b(murió|falleció|se fue|se marchó|entierro|último día|última vez)\b", low):
        return "una despedida"
    if re.search(r"\b(mi|mis|yo|me)\b", low):
        return "un recuerdo en primera persona"
    return "una frase muy corta" if len(first.split()) <= 7 else "una escena"


def mechanism(title: str, text: str) -> str:
    """De qué va por dentro: lo que más distingue a los que triunfan de los que no."""
    name, start = title.lower(), f"{title}. {' '.join(re.split(r'(?<=[.!?…]) ', text)[:3])}".lower()
    if re.search(r"\bguarda(ba|ban|do|ndo)?\b|\bcaj[oó]n|\bcajas?\b|\bdesv[aá]n|\barmario|\bhucha|\bescond", name):
        return "un objeto guardado"
    if re.search(r"\bnunca\b|\bsiempre\b|\bcada\b|\bsin\b", start) or re.search(r"^por qué (el|la|un|una|mi|aquel)\b.*\w+(aba|ía)\b", name):
        return "alguien hace algo raro a la vista"
    if re.search(r"\bcarta|\bencontr|\bapareci", start):
        return "un hallazgo"
    return "otra cosa"


def traits(row: dict[str, Any]) -> dict[str, str]:
    title, text, long = row.get("title") or "", row.get("text") or "", row.get("form") == "long"
    found: dict[str, str] = {"titulo": title_kind(title), "titulo_largo": "título de hasta 6 palabras" if len(title.split()) <= 6 else "título de 7 a 10 palabras" if len(title.split()) <= 10 else "título de más de 10 palabras"}
    if text and not long:
        found["mecanismo"] = mechanism(title, text)
    if text and " / " not in text:  # los largos guardan solo el resumen de cada historia
        words = len(text.split())
        found["arranque"] = opening(text)
        found["duracion"] = "más de un minuto" if words > 160 else "más de 45 segundos" if words > 115 else "de 35 a 45 segundos" if words > 88 else "menos de 35 segundos"
    if not long:
        who = f"{title} {text[:400]}".lower()
        found["protagonista"] = next((name for name, pattern in WHO if re.search(pattern, title.lower())), None) or next((name for name, pattern in WHO if re.search(pattern, who)), "otras personas")
    sent = [n["sent"] for n in (row.get("networks") or {}).values() if n.get("sent")]
    if sent:
        when = datetime.fromisoformat(min(sent).replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Madrid"))
        found["hora"] = "por la mañana" if when.hour < 12 else "a mediodía" if when.hour < 16 else "por la tarde" if when.hour < 20 else "por la noche"
        found["dia"] = "en fin de semana" if when.weekday() >= 5 else "entre semana"
    return found


def comments(youtube: Any, channel: str) -> list[dict[str, Any]]:
    """Lo que escribe la gente. Se lee para aprender y no se guarda: el repositorio es público."""
    try:
        items = youtube.commentThreads().list(part="snippet", allThreadsRelatedToChannelId=channel, order="time", maxResults=100, textFormat="plainText").execute().get("items", [])
        result = []
        for item in items:
            top = item["snippet"]["topLevelComment"]["snippet"]
            if (top.get("authorChannelId") or {}).get("value") != channel:
                result.append({"video": item["snippet"].get("videoId", ""), "comentario": top["textDisplay"][:300], "me_gusta": top.get("likeCount", 0)})
        return sorted(result, key=lambda c: -c["me_gusta"])[:40]
    except Exception as exc:  # noqa: BLE001 - con los comentarios cerrados se aprende igual de lo demás
        log.info("Sin comentarios de los que aprender: %s", type(exc).__name__)
        return []


def retitled() -> list[dict[str, Any]]:
    return [{"antes": c["antes"], "despues": c["despues"], "resultado": c["resultado"], "visitas_antes": c["visitas_antes"], "visitas_despues": c.get("visitas_despues")}
            for c in _read("rescates.json", {}).values() if c.get("resultado")][-15:]


def owner_choices(entries: list[dict[str, Any]], decided: dict[str, Any], folder: Path | None = None) -> dict[str, Any]:
    """Su criterio también enseña: conoce a su público y el canal es suyo."""
    names = {e.get("youtube_id") or e.get("video_hash"): e.get("title") for e in entries if e.get("title")}
    known, automatic = changes.load(folder), _read("rescates.json", {})
    found = {
        "ha_pedido_otro_como": [names[o["like"]] for o in decided["orders"] if o["like"] in names],
        "ideas_que_ha_pedido": [o["idea"][:200] for o in decided["orders"] if o["idea"]],
        "ha_cancelado": [names[v] for v, c in known.items() if c.get("cancelled") and not c.get("deleted") and names.get(v)],
        "titulos_que_ha_puesto_a_mano": [c["title"] for v, c in known.items() if c.get("title") and v not in automatic],
        "temas_que_ha_apagado": decided["excluded"], "indicaciones": [decided["notes"]] if decided["notes"] else [],
    }
    return {k: v[-12:] for k, v in found.items() if v}
