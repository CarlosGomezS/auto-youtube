"""Guion de vídeo largo para dormir: primero el índice y después los capítulos, por partes."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator

from .llm import LLM, PROVIDERS, LLMError, LLMRefusal, LLMUnavailable
from .script_generator import ScriptError, UnsuitableTopic, _obj, capitalize, clean_tags, missing_accents, unescape
from .story_memory import SAME_STORY, overlap, sketch
from .themes import get_theme
from .topic_selector import Idea

log = logging.getLogger("guion largo")

_STR = {"type": "string"}
_LIST = {"type": "array", "items": _STR}
OUTLINE_SCHEMA = _obj({
    "suitable": {"type": "boolean"}, "unsuitable_reason": _STR,
    "topic": {"type": "string", "description": "Tema en 3 a 8 palabras"},
    "fiction": {"type": "boolean", "description": "true si la historia o sus personajes son inventados"},
    "original_angle": {"type": "string", "description": "Qué recorrido hace esta historia y qué la distingue"},
    "title_variants": _LIST, "title": _STR, "description": _STR, "tags": _LIST,
    "thumbnail_text": {"type": "string", "description": "De 2 a 5 palabras"},
    "thumbnail_query": {"type": "string", "description": "Imagen de portada, en inglés, de 2 a 4 palabras"},
    "chapters": {"type": "array", "items": _obj({
        "title": {"type": "string", "description": "De 2 a 6 palabras"},
        "summary": {"type": "string", "description": "Qué se cuenta: hechos, escenas y detalles concretos"},
        "visual_queries": _LIST,
    })},
})
CHAPTERS_SCHEMA = _obj({"chapters": {"type": "array", "items": _obj({"paragraphs": _LIST})}})

STORY_SCHEMA = _obj({"scenes": {"type": "array", "items": _obj({
    "text": {"type": "string", "description": "Lo que dice el narrador: de 12 a 32 palabras"},
    "visual_query": {"type": "string", "description": "Lo que se ve mientras lo dice: en inglés, de 2 a 5 palabras"}})}})

COLLECTION_REQUEST = """Prepara el índice de {kind} de unos {minutes} minutos: {chapters} historias independientes. Orden: {style}

- Exactamente {chapters} capítulos, y cada uno es una historia completa y distinta. title: su título, de 2 a 6 palabras, que \
el narrador leerá en voz alta («El banco de la estación»).
- Variedad de verdad: como mucho dos de las historias tratan de madres, padres, hijos, hermanos o abuelos. Las demás, de mundos \
distintos: amistad, amor a cualquier edad, vecinos, oficios, viajes, el mar, un hospital de noche, una escuela, músicos, un pueblo, \
un equipo, animales, desconocidos. Ninguna se parece a las de ya_publicados_no_repetir, ni en el giro ni en el objeto.
- Un protagonista por historia, con nombres, edades y oficios distintos. Reparte las edades de verdad: niños, \
adolescentes, veinteañeros, gente de cuarenta y mayores; como mucho tres pasan de los sesenta. Repasa que no todos los títulos \
sean objetos («El reloj de...»): usa también momentos, personas y frases. Como mucho UNA historia gira en torno a una carta, una nota o \
un papel encontrado, y como mucho otra en torno a un objeto heredado: el resto, encuentros, conversaciones, decisiones, \
esperas, gestos, disculpas y segundas oportunidades.
- summary: 4 o 5 frases con la historia entera: quién es (nombre, edad, oficio), dónde y cuándo, qué quiere, qué giro hay y \
cómo termina. Repasa que cuadre: que cada cosa tenga su porqué y que el final se deduzca de lo contado.
- visual_queries: lista vacía.
- 3 títulos de 45 a 85 caracteres que {titles}. title es el mejor, copiado tal cual.
- description, con saltos de línea: una primera frase de menos de 140 caracteres con la palabra clave; después 2 o 3 frases \
que inviten a escuchar; una pregunta personal («¿Cuál te ha llegado más?»); y en la última línea, 3 hashtags. No pongas la \
lista de historias: se añade sola.
- tags: de 10 a 15. thumbnail_text: evocador y corto. thumbnail_query: una imagen sencilla y melancólica, sin caras.
- fiction=true: son inventadas, y ni los títulos ni la descripción pueden decir que ocurrieron de verdad.
- suitable=false solo si el tema no es apto para todos los públicos."""

REVIEW_COLLECTION = """Revisa este índice como un editor exigente y devuelve la versión definitiva completa, con {chapters} historias.
1. Lógica: en cada historia, ¿alguien preguntaría «¿y eso por qué?» sin tener respuesta? ¿Cuadran edades, años, distancias y quién \
sabía qué? ¿El giro explica lo que intrigaba? Lo que no cuadre, cámbialo de raíz.
2. Variedad: sustituye las que se parezcan entre sí o a las de ya_publicados_no_repetir (mismo giro, mismo objeto, mismo tipo de \
personaje). Como mucho dos de familia y una con algo encontrado.
3. Emoción: que cada una tenga un momento concreto que apriete la garganta y un final que consuele, sin tópicos.
4. Ortografía y mayúsculas impecables, castellano de España. suitable y los demás campos se conservan."""

STORY_REQUEST = """Escribe completa esta historia, y solo esta:

Título: {title}
Argumento: {summary}

El vídeo trae además estas otras, que ya están contadas aparte (no uses sus personajes, objetos ni giros): {others}

Respeta el nombre, el lugar y el giro del argumento. Unas {words} palabras (nunca menos de {minimum}), en \
escenas de 12 a 32 palabras. Son al menos 14 escenas. Tómate tu tiempo: presenta a la persona con un detalle, deja que la quieran, y no corras en el final.
- No leas el título ni digas «historia». No la cierres con una moraleja.
- Antes de responder, reléela como quien no la conoce: ¿se entiende todo a la primera?, ¿cuadra?, ¿cada visual_query enseña \
lo que dice su frase? Corrige lo que falle."""

OUTLINE_REQUEST = """Prepara el índice de {kind} de unos {minutes} minutos. Estructura: {style}

- Exactamente {chapters} capítulos que avancen: cada uno con un lugar, un momento o un asunto distinto, y con material de \
sobra para {words} palabras. El primero atrapa o acoge al oyente; el último cierra la historia.
- summary: 3 o 4 frases con los hechos y detalles concretos que se contarán, sin repetir nada entre capítulos.
- visual_queries: 6 por capítulo, en inglés, de 2 a 4 palabras, muy distintas entre sí. Vídeos de archivo serenos que \
existan de verdad ("candle flame dark", "misty mountains morning", "old stone street night"). Sin personas mirando a \
cámara, sin elementos modernos si la época es antigua, sin marcas ni texto.
- 3 títulos de 45 a 85 caracteres que {titles}. title es el mejor, copiado tal cual.
- description, con saltos de línea: una primera frase de menos de 140 caracteres con la palabra clave; después 2 o 3 frases \
que inviten a escuchar; una pregunta amable («¿Desde dónde nos escuchas?»); y en la última línea, 3 hashtags. No pongas la \
lista de capítulos: se añade sola.
- tags: de 10 a 15. thumbnail_text: evocador y corto («Una noche en Roma»).
- fiction=true si es un relato inventado: entonces ni los títulos ni la descripción pueden decir que ocurrió de verdad.
- suitable=false solo si el tema no puede contarse sin inventar hechos."""

CHAPTERS_REQUEST = """Índice completo de la historia:
{outline}

Escribe ahora {which}, y nada más. Cada capítulo: unas {words} palabras (nunca menos de {minimum}), en párrafos de 45 a 80 \
palabras. No anuncies el capítulo ni digas su título.{context}"""


def validate_outline(data: Any, chapters: int, spanish: bool, queries: bool = True) -> list[str]:
    errors = [f"{'/'.join(map(str, e.path)) or 'raíz'}: {e.message}"
              for e in Draft202012Validator(OUTLINE_SCHEMA).iter_errors(data)]
    if errors or not data["suitable"]:
        return errors
    if len(data["chapters"]) != chapters:
        errors.append(f"hay {len(data['chapters'])} capítulos y deben ser {chapters}")
    if queries and any(len(c["visual_queries"]) < 4 for c in data["chapters"]):
        errors.append("cada capítulo necesita 6 visual_queries")
    if any(not 3 <= len(c["title"]) <= 60 for c in data["chapters"]):
        errors.append("los títulos de capítulo deben tener entre 3 y 60 caracteres")
    if len(data["title_variants"]) != 3 or data["title"] not in data["title_variants"]:
        errors.append("hacen falta 3 title_variants y title debe ser una de ellas")
    if any(not 20 <= len(t) <= 95 or re.search(r"[<>#]", t) for t in data["title_variants"]):
        errors.append("los títulos deben tener entre 20 y 95 caracteres, sin <, > ni #")
    if not 1 <= len(data["thumbnail_text"].split()) <= 6:
        errors.append("thumbnail_text debe tener de 2 a 5 palabras")
    if not data["description"].strip() or len(data["description"]) > 3000 or not data["topic"].strip():
        errors.append("description (hasta 3000 caracteres) y topic son obligatorios")
    if len(data["tags"]) < 3:
        errors.append("faltan tags")
    if spanish:
        text = " ".join([*data["title_variants"], re.sub(r"#\w+", "", data["description"]), data["thumbnail_text"],
                         *(c["title"] for c in data["chapters"])])
        wrong = missing_accents(text)
        if wrong:
            errors.append("faltan tildes o eñes: " + ", ".join(wrong[:12]))
    return errors


def validate_chapters(data: Any, count: int, minimum: int, spanish: bool) -> list[str]:
    errors = [e.message for e in Draft202012Validator(CHAPTERS_SCHEMA).iter_errors(data)]
    if errors:
        return errors
    if len(data["chapters"]) != count:
        return [f"has escrito {len(data['chapters'])} capítulos y se pedían {count}"]
    for i, chapter in enumerate(data["chapters"], 1):
        text = " ".join(chapter["paragraphs"])
        words = len(text.split())
        if words < minimum:
            errors.append(f"el capítulo {i} de esta entrega tiene {words} palabras: amplíalo hasta pasar de {minimum}, con detalles nuevos")
        if re.search(r"[*#\[\]]|https?://", text):
            errors.append(f"el capítulo {i} de esta entrega lleva símbolos que no se pueden leer en voz alta")
        if spanish:
            wrong = missing_accents(text)
            if wrong or len(re.findall(r"[áéíóúñ]", text.lower())) < words / 40:
                errors.append("faltan tildes o eñes: " + (", ".join(wrong[:12]) or "reescribe el texto con ortografía correcta"))
    return errors


def validate_story(data: Any, minimum: int, spanish: bool, told: list[str] | None = None) -> list[str]:
    errors = [e.message for e in Draft202012Validator(STORY_SCHEMA).iter_errors(data)]
    if errors:
        return errors
    if any(not s["text"].strip() or not s["visual_query"].strip() for s in data["scenes"]):
        errors.append("todas las escenas necesitan text y visual_query")
    text = " ".join(s["text"] for s in data["scenes"])
    if any(overlap(sketch(text), sketch(other)) > SAME_STORY for other in told or []):
        errors.append("esta historia repite otra del mismo vídeo: escribe la del argumento que se te ha dado")
    long = [s["text"][:40] for s in data["scenes"] if len(s["text"].split()) > 48]
    if long:
        errors.append(f"escenas demasiado largas, divídelas: {'; '.join(long[:4])}")
    return errors + validate_chapters({"chapters": [{"paragraphs": [s["text"] for s in data["scenes"]]}]}, 1, minimum, spanish)


def split_paragraphs(paragraphs: list[str], limit: int = 95) -> list[str]:
    """Trocea los párrafos muy largos por frases: la voz respira mejor y un fallo de red cuesta menos."""
    result: list[str] = []
    for paragraph in paragraphs:
        current: list[str] = []
        for sentence in re.split(r"(?<=[.!?…])\s+", re.sub(r"\s+", " ", paragraph).strip()):
            if current and len(" ".join([*current, sentence]).split()) > limit:
                result.append(" ".join(current))
                current = []
            current.append(sentence)
        if " ".join(current).strip():
            result.append(" ".join(current))
    return result


class LongScriptGenerator:
    def __init__(self, cfg: dict[str, Any], llm: LLM | None = None):
        self.cfg, self.opts, self.sleep = cfg, cfg["script"], cfg["sleep"]
        self.llm = llm or PROVIDERS[self.opts["provider"]](self.opts)
        self.spanish = cfg["upload"]["language_code"].startswith("es")

    def _ask(self, system: str, request: str, schema: dict[str, Any], check: Any) -> dict[str, Any]:
        messages = [{"role": "user", "content": request}]
        errors: list[str] = []
        for attempt in range(1, self.opts["max_attempts"] + 1):
            try:
                text = self.llm.ask(system, messages, schema)
            except LLMUnavailable:
                raise
            except LLMRefusal as exc:
                raise UnsuitableTopic(str(exc)) from exc
            except LLMError as exc:
                raise ScriptError(str(exc)) from exc
            try:
                data = unescape(json.loads(text))
                errors = check(data)
            except ValueError as exc:
                errors = [f"JSON no válido: {exc}"]
            if not errors:
                return data
            log.warning("Respuesta no válida (intento %d): %s", attempt, "; ".join(errors)[:400])
            messages += [{"role": "assistant", "content": text},
                         {"role": "user", "content": "Corrige esto y devuelve el JSON completo:\n- " + "\n- ".join(errors)}]
        raise ScriptError("No se ha obtenido un guion largo válido: " + "; ".join(errors)[:300])

    lessons: dict[str, Any] | None = None  # lo aprendido de los vídeos anteriores
    memory: Any = None  # historias de todos los vídeos anteriores

    def _check_story(self, data: Any, minimum: int, told: list[str]) -> list[str]:
        errors = validate_story(data, minimum, self.spanish, told)
        if not errors and self.memory:
            repeated = self.memory.repeats(" ".join(s["text"] for s in data["scenes"]))
            if repeated:
                errors = [f"se parece demasiado a «{repeated}», ya contada en otro vídeo: cambia personaje, lugar y detalles"]
        return errors

    def _write_stories(self, system: str, chapters: list[dict[str, Any]], words: int, minimum: int) -> None:
        told: list[str] = []
        for number, chapter in enumerate(chapters, 1):
            others = "; ".join(c["title"] for c in chapters if c is not chapter)
            answer = self._ask(system, STORY_REQUEST.format(title=chapter["title"], summary=chapter["summary"], others=others,
                                                            words=words, minimum=minimum),
                               STORY_SCHEMA, lambda d: self._check_story(d, minimum, told))
            scenes = answer["scenes"]
            for scene in scenes:
                scene["text"] = capitalize(scene["text"])
            told.append(" ".join(s["text"] for s in scenes))
            # El narrador anuncia el título; se oye sobre la primera imagen de la historia.
            chapter["paragraphs"] = [chapter["title"].rstrip(".") + ".", *(re.sub(r"\s+", " ", s["text"]).strip() for s in scenes)]
            chapter["visual_queries"] = [scenes[0]["visual_query"], *(s["visual_query"].strip() for s in scenes)]
            log.info("Historia %d, «%s»: %s", number, chapter["title"], " ".join(chapter["paragraphs"][1:]))

    def generate(self, idea: Idea, style: str = "", published: list[dict[str, str]] | None = None) -> dict[str, Any]:
        theme, count = get_theme(self.cfg), self.sleep["chapters"]
        words = int(self.sleep["minutes"] * self.sleep["words_per_minute"] / count)
        minimum = int(words * (0.65 if self.sleep.get("collection") else 0.45))  # el modelo tiende a quedarse corto; el total se comprueba al final
        system = theme.script.format(language=self.cfg["content"]["language"],
                                     today=datetime.now(ZoneInfo(self.cfg["trends"]["timezone"])).strftime("%d/%m/%Y"))
        collection = self.sleep.get("collection", False)
        source: dict[str, Any] = {"tema": idea.topic, "gancho": idea.hook, "angulo": idea.angle}
        if idea.outlier:
            source["video_que_funciona"] = {"titulo": idea.outlier.title, "descripcion": idea.outlier.description[:600]}
        if published:
            source["ya_publicados_no_repetir"] = published
        if self.lessons:
            source["lecciones_de_lo_que_gusta"] = self.lessons
        payload = json.dumps(source, ensure_ascii=False, indent=1).replace("<", "‹")
        outline = self._ask(system, f"<idea>\n{payload}\n</idea>\n\n" + (COLLECTION_REQUEST if collection else OUTLINE_REQUEST).format(
            minutes=self.sleep["minutes"], chapters=count, words=words, style=theme.styles.get(style, "libre"),
            kind=theme.kind, titles=theme.titles),
            OUTLINE_SCHEMA, lambda d: validate_outline(d, count, self.spanish, not collection))
        if not outline["suitable"]:
            raise UnsuitableTopic(outline["unsuitable_reason"] or "tema no apto")
        if collection:
            outline = self._ask(system, f"<idea>\n{payload}\n</idea>\n\n<indice>\n{json.dumps(outline, ensure_ascii=False)}\n</indice>\n\n"
                                + REVIEW_COLLECTION.format(chapters=count), OUTLINE_SCHEMA,
                                lambda d: validate_outline(d, count, self.spanish, False))
        log.info("Índice: '%s' | %s", outline["title"], " · ".join(c["title"] for c in outline["chapters"]))

        index = "\n".join(f"{i}. {c['title']}: {c['summary']}" for i, c in enumerate(outline["chapters"], 1))
        if collection:
            self._write_stories(system, outline["chapters"], self.sleep["words_per_story"], self.sleep["min_words_per_story"])
        step, last = self.sleep["chapters_per_call"], ""
        for start in range(0, 0 if collection else count, step):
            batch = outline["chapters"][start:start + step]
            names = " y ".join(f"el capítulo {start + i + 1}" for i in range(len(batch)))
            context = f"\n\nEl capítulo anterior terminaba así; continúa con naturalidad, sin repetirlo:\n«{last}»" if last else ""
            answer = self._ask(system, CHAPTERS_REQUEST.format(outline=index, which=names, words=words, minimum=minimum,
                                                               context=context),
                               CHAPTERS_SCHEMA, lambda d, n=len(batch): validate_chapters(d, n, minimum, self.spanish))
            for chapter, written in zip(batch, answer["chapters"]):
                chapter["paragraphs"] = split_paragraphs(written["paragraphs"])
            last = batch[-1]["paragraphs"][-1]
        total = sum(len(p.split()) for c in outline["chapters"] for p in c["paragraphs"])
        if total < self.sleep["min_minutes"] * self.sleep["words_per_minute"]:
            raise ScriptError(f"La historia se queda corta: {total} palabras")
        log.info("Historia lista: %d palabras en %d capítulos", total, count)
        log.info("Comienzo: %s", " ".join(outline["chapters"][0]["paragraphs"][:2]))
        log.info("Mitad: %s", outline["chapters"][count // 2]["paragraphs"][1])
        log.info("Final: %s", outline["chapters"][-1]["paragraphs"][-1])
        description = re.sub(r"[<>]", "", outline["description"].strip())
        outline["description"] = description[:1].upper() + description[1:]
        footer = (self.cfg["upload"].get("description_footer") or "").strip()
        outline["footer"] = f"Relato de ficción. {footer}" if outline["fiction"] else footer
        outline["tags"] = clean_tags(outline["tags"])
        return outline


def timestamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def add_chapters(description: str, titles: list[str], starts: list[float], footer: str) -> str:
    """Los capítulos de YouTube: el primero en 00:00 y con el formato que reconoce."""
    *body, last = description.rstrip().split("\n")
    hashtags = last if last.lstrip().startswith("#") else ""
    text = "\n".join(body).rstrip() if hashtags else description.rstrip()
    lines = [f"{timestamp(s)} {t}" for s, t in zip(starts, titles)]
    return "\n\n".join(part for part in (text, "Capítulos\n" + "\n".join(lines), footer, hashtags) if part)
