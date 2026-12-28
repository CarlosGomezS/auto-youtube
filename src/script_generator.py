"""Analiza por qué funcionó el outlier y escribe un guion original en JSON validado."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator

from .llm import LLM, PROVIDERS, LLMError, LLMRefusal, LLMUnavailable
from .state_store import normalize_topic
from .topic_selector import Idea
from .themes import get_theme

log = logging.getLogger("script")

MAX_TITLE, MAX_DESCRIPTION, MAX_TAGS = 75, 5000, 480
COPIED_WORDS = 8  # secuencia idéntica que se considera copia


def _obj(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


_STR = {"type": "string"}
SCRIPT_SCHEMA = _obj({
    "suitable": {"type": "boolean", "description": "false si el tema no es apto"},
    "unsuitable_reason": _STR,
    "topic": {"type": "string", "description": "Tema en 3 a 8 palabras"},
    "analysis": _obj({"why_it_worked": _STR, "curiosity_gap": _STR, "pacing": _STR, "title_structure": _STR}),
    "fiction": {"type": "boolean", "description": "true si los hechos o personajes son inventados"},
    "original_angle": {"type": "string", "description": "Qué aporta este vídeo que no estaba en el original"},
    "title_variants": {"type": "array", "items": _STR},
    "title": {"type": "string", "description": "La mejor de las variantes, copiada literalmente"},
    "description": _STR,
    "tags": {"type": "array", "items": _STR},
    "scenes": {"type": "array", "items": _obj({
        "narration": _STR,
        "visual_query": {"type": "string", "description": "2 a 5 palabras en inglés para un banco de vídeos"},
    })},
    "thumbnail_prompt": _STR,
    "thumbnail_text": {"type": "string", "description": "Máximo 4 palabras"},
})


class ScriptError(RuntimeError):
    """El modelo no ha producido un guion válido."""


class UnsuitableTopic(ScriptError):
    """El tema no es apto; conviene probar con el siguiente outlier."""


# ---------- Validación pura (cubierta por tests) ----------

def words_of(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def copied_sequence(text: str, source: str, size: int = COPIED_WORDS) -> str | None:
    """Primera secuencia de `size` palabras seguidas que aparece en ambos textos."""
    a, b = words_of(text), words_of(source)
    known = {tuple(b[i:i + size]) for i in range(len(b) - size + 1)}
    return next((" ".join(a[i:i + size]) for i in range(len(a) - size + 1) if tuple(a[i:i + size]) in known), None)


# Formas que en español llevan tilde siempre (o casi siempre): delatan un texto escrito sin acentos.
UNACCENTED = re.compile(
    r"\b(\w+(?:c|[^\Ws]s)ion|mas|limites?|tambien|despues|ademas|segun|asi|aqui|ahi|alla|atras|detras|jamas|quiza|quizas|dias?|"
    r"anos?|espana|espanol|energia|teoria|fisica|quimica|matematicas?|cientificos?|cientificas?|historicos?|historicas?|"
    r"oceanos?|atomos?|unicos?|unicas?|ultimos?|ultimas?|rapidos?|rapidas?|numeros?|facil|dificil|"
    r"increible|todavia|habia|podria|tenia|traves|galactic[oa]s?|crater|area|arbol)\b", re.I)


def capitalize(text: str) -> str:
    """Mayúscula al empezar cada frase: algunos modelos lo escriben todo en minúsculas."""
    return re.sub(r"(^|[.!?…]\s+|\n\s*)([¿¡«\"]*)([a-záéíóúñü])", lambda m: m[1] + m[2] + m[3].upper(), text)


def unescape(value: Any) -> Any:
    """Algunos modelos escriben una barra y una ene en vez de un salto de línea real."""
    if isinstance(value, str):
        return value.replace("\\r", "").replace("\\n", "\n").replace('\\"', '"')
    if isinstance(value, list):
        return [unescape(v) for v in value]
    return {k: unescape(v) for k, v in value.items()} if isinstance(value, dict) else value


def missing_accents(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in UNACCENTED.finditer(text)})


def validate_script(data: Any, *, min_words: int, max_words: int, source_title: str = "",
                    source_text: str = "", spanish: bool = False, banned: str = "") -> list[str]:
    """Lista de problemas; vacía si el guion es válido."""
    errors = [f"{'/'.join(map(str, e.path)) or 'raíz'}: {e.message}"
              for e in Draft202012Validator(SCRIPT_SCHEMA).iter_errors(data)]
    if errors or not data["suitable"]:
        return errors
    if len(data["title_variants"]) != 3:
        errors.append("title_variants debe tener exactamente 3 títulos")
    if data["title"] not in data["title_variants"]:
        errors.append("title debe ser una de las title_variants")
    for title in data["title_variants"]:
        if not 10 <= len(title) <= MAX_TITLE or re.search(r"[<>#]", title):
            errors.append(f"título no válido (10 a {MAX_TITLE} caracteres, sin <, > ni #): {title!r}")
    if source_title and SequenceMatcher(None, normalize_topic(data["title"]), normalize_topic(source_title)).ratio() > 0.9:
        errors.append("el título es casi idéntico al del vídeo original")
    if not data["description"].strip() or len(data["description"]) > 4000:
        errors.append("description debe tener entre 1 y 4000 caracteres")
    if not 1 <= len(re.findall(r"#\w+", data["description"])) <= 5:
        errors.append("description debe llevar entre 1 y 5 hashtags")
    if not 3 <= len(data["tags"]) <= 25:
        errors.append("tags debe tener entre 3 y 25 elementos")
    if len(data["scenes"]) < 3:
        errors.append("hacen falta al menos 3 escenas")
    if any(not s["narration"].strip() or not s["visual_query"].strip() for s in data["scenes"]):
        errors.append("todas las escenas necesitan narration y visual_query")
    if not data["topic"].strip():
        errors.append("topic está vacío")
    if not 1 <= len(data["thumbnail_text"].split()) <= 5:
        errors.append("thumbnail_text debe tener de 1 a 5 palabras")
    narration = " ".join(s["narration"] for s in data["scenes"])
    count = len(narration.split())
    if not min_words <= count <= max_words:
        errors.append(f"la narración tiene {count} palabras y debe tener entre {min_words} y {max_words}")
    if re.search(r"https?://|[*#\[\]]", narration):
        errors.append("la narración se lee en voz alta: sin enlaces, hashtags, asteriscos ni corchetes")
    if banned:
        found = re.search(banned, " ".join([data["title"], data["description"], narration]), re.I)
        if found:
            errors.append(f"tema no permitido en este tipo de vídeo ('{found.group(0)}'): cambia el enfoque o marca suitable=false")
    if spanish:
        visible = " ".join([*data["title_variants"], re.sub(r"#\w+", "", data["description"]), data["thumbnail_text"], narration])
        wrong = missing_accents(visible)
        if len(re.findall(r"[áéíóúñ]", narration.lower())) < count / 40:
            errors.append("la narración está escrita casi sin tildes ni eñes: reescríbela entera con ortografía correcta")
        if wrong:
            errors.append("faltan tildes o eñes; revisa la ortografía de todo el texto, por ejemplo: " + ", ".join(wrong[:12]))
    claims = " ".join([*data["title_variants"], data["description"], *data["tags"], narration])
    if data["fiction"] and re.search(r"(historia|hechos?|caso|basad[oa] en)\s+(muy\s+)?real(es)?\b|#\w*real\b", claims, re.I):
        errors.append("es ficción: no puede presentarse como historia real en títulos, descripción, etiquetas ni narración")
    copied = copied_sequence(narration, source_text)
    if copied:
        errors.append(f"copia literal del original: '{copied}'")
    return errors


def clean_tags(tags: list[str]) -> list[str]:
    """YouTube admite 500 caracteres en total; las etiquetas con espacios suman 2 por las comillas."""
    result, total = [], 0
    for tag in dict.fromkeys(re.sub(r"[<>#,\"]", "", t).strip() for t in tags):
        cost = len(tag) + (2 if " " in tag else 0) + 1
        if 1 < len(tag) <= 100 and total + cost <= MAX_TAGS:
            result.append(tag)
            total += cost
    return result


def finalize(data: dict[str, Any], footer: str) -> dict[str, Any]:
    data = {**data, "title": capitalize(data["title"]), "scenes": [{**s, "narration": capitalize(s["narration"].strip())} for s in data["scenes"]]}
    out = dict(data)
    description = capitalize(re.sub(r"[<>]", "", data["description"].strip()))
    if data["fiction"]:
        footer = f"Relato de ficción. {footer.strip()}"
    if footer.strip():
        description += "\n\n" + footer.strip()
    out["description"] = description[:MAX_DESCRIPTION]
    out["tags"] = clean_tags(data["tags"])
    out["narration_script"] = " ".join(s["narration"].strip() for s in data["scenes"])
    out["visual_queries"] = [s["visual_query"].strip() for s in data["scenes"]]
    return out


# ---------- Generación ----------

FORMAT_RULES = {
    "short": "Formato Short vertical: de 7 a 12 escenas de una o dos frases.",
    "long": "Vídeo largo horizontal: de 25 a 60 escenas de una a tres frases, organizadas en bloques que renueven la intriga.",
}

REVIEW = """Revisa tu guion como editor escéptico y devuelve la versión definitiva completa.
1. Elimina o matiza cualquier dato, fecha, cifra o nombre del que no estés seguro.
2. Refuerza la primera frase si no atrapa en 3 segundos, corta el relleno y cambia cualquier tópico por un detalle concreto.
3. Corrige la ortografía (tildes, eñes, ¿ ¡). Mejora título y descripción: palabra clave al principio, más ganas de verlo y ninguna promesa que el vídeo no cumpla.
4. Comprueba la lógica paso a paso, como un espectador puntilloso: que el giro explique de verdad lo que intrigaba, que las \
causas lleven a esas consecuencias (tiempos, cantidades, quién sabía qué, delante o detrás, antes o después) y que nada se \
contradiga. Si algo no cuadra, cambia la historia, no lo disimules.
5. Ahora eres alguien que se aburre enseguida y ha parado el dedo por el título. ¿La primera frase enseña ya lo que el título promete? ¿En \
qué frase pasarías al siguiente vídeo? Esa frase se quita o se cambia por algo que pase. Cada frase abre una duda o la responde.
6. Mantén la longitud entre {min_words} y {max_words} palabras de narración."""


def word_limits(cfg: dict[str, Any]) -> tuple[int, int]:
    seconds = cfg["content"]["target_seconds"][cfg["content"]["format"]]
    target = seconds * cfg["script"]["words_per_minute"] / 60
    return int(target * 0.75), int(target * 1.1)


class ScriptGenerator:
    def __init__(self, cfg: dict[str, Any], llm: LLM | None = None):
        self.cfg, self.opts = cfg, cfg["script"]
        self.llm = llm or PROVIDERS[self.opts["provider"]](self.opts)

    def _ask(self, system: str, messages: list[dict[str, Any]]) -> str:
        try:
            return self.llm.ask(system, messages, SCRIPT_SCHEMA)
        except LLMUnavailable:
            raise
        except LLMRefusal as exc:
            raise UnsuitableTopic(str(exc)) from exc
        except LLMError as exc:
            raise ScriptError(str(exc)) from exc

    def _valid_answer(self, system: str, messages: list[dict[str, Any]], checks: dict[str, Any]) -> dict[str, Any]:
        """Pide el JSON y, si no pasa la validación, devuelve los errores al modelo para que corrija."""
        errors: list[str] = []
        for attempt in range(1, self.opts["max_attempts"] + 1):
            text = self._ask(system, messages)
            messages.append({"role": "assistant", "content": text})
            try:
                data = unescape(json.loads(text))
                errors = validate_script(data, **checks)
            except ValueError as exc:
                errors = [f"JSON no válido: {exc}"]
            if not errors:
                if not data["suitable"]:
                    raise UnsuitableTopic(data["unsuitable_reason"] or "tema no apto")
                return data
            log.warning("Guion no válido (intento %d): %s", attempt, "; ".join(errors))
            messages.append({"role": "user", "content": "Corrige estos problemas y devuelve el JSON completo:\n- " + "\n- ".join(errors)})
        raise ScriptError("No se ha obtenido un guion válido: " + "; ".join(errors))

    lessons: dict[str, Any] | None = None  # lo aprendido de los vídeos anteriores

    def generate(self, idea: Idea, style: str = "",
                 published: list[dict[str, str]] | None = None, brief: str = "") -> dict[str, Any]:
        low, high = word_limits(self.cfg)
        theme = get_theme(self.cfg)
        system = theme.script.format(language=self.cfg["content"]["language"], min_words=low, max_words=high,
                               today=datetime.now(ZoneInfo(self.cfg["trends"]["timezone"])).strftime("%d/%m/%Y"),
                               format_rules=FORMAT_RULES[self.cfg["content"]["format"]])
        outlier, blocks = idea.outlier, []
        if idea.angle:
            blocks.append(("idea", {"tema": idea.topic, "gancho": idea.hook, "angulo": idea.angle, "por_que_ahora": idea.why_now}))
        if idea.signals:
            blocks.append(("actualidad", [{"titular": s.title, "detalle": s.details} for s in idea.signals]))
        if published:
            blocks.append(("ya_publicados", published))
        if self.lessons:
            blocks.append(("lecciones", self.lessons))
        if outlier:
            blocks.append(("video_original", {
                "titulo": outlier.title, "descripcion": outlier.description[:1500], "etiquetas": outlier.tags,
                "duracion_segundos": outlier.duration_seconds, "vistas": outlier.views,
                "suscriptores": outlier.subscribers, "vistas_entre_mediana_del_canal": outlier.ratio_median,
                "transcripcion": (outlier.transcript or "no disponible")[:self.opts["max_transcript_chars"]],
            }))
        # Sin '<', el texto ajeno no puede cerrar la etiqueta y colar instrucciones.
        content = "\n\n".join(f"<{name}>\n{json.dumps(value, ensure_ascii=False, indent=1).replace('<', '‹')}\n</{name}>"
                              for name, value in blocks)
        request = "Analízalo y escribe el guion original."
        if published:
            request += (" No repitas el mecanismo ni el objeto de ningún vídeo de <ya_publicados>: ni el mismo hallazgo, ni la "
                        "misma revelación, ni el mismo final con otro personaje.")
        if self.lessons:
            request += (" Aplica las <lecciones>: salen de medir qué ha gustado y qué no en el canal. Usa el mecanismo, no copies "
                        "ninguna historia, y si alguna choca con tus normas, mandan las normas.")
        if style:
            request += f" Estructura narrativa de este vídeo: {theme.styles[style]}"
        if brief:
            request += f" {brief}"
        messages: list[dict[str, Any]] = [{"role": "user", "content": f"{content}\n\n{request}"}]
        sources = [f"{s.title}\n{s.details}" for s in idea.signals]
        if outlier:
            sources += [outlier.description, outlier.transcript or ""]
        checks = dict(min_words=low, max_words=high, source_title=outlier.title if outlier else "",
                      source_text="\n".join(sources), spanish=self.cfg["upload"]["language_code"].startswith("es"), banned=theme.banned)
        data = self._valid_answer(system, messages, checks)
        if self.opts["review_pass"]:
            messages.append({"role": "user", "content": REVIEW.format(min_words=low, max_words=high) + (f"\n\n{brief}" if brief else "")})
            data = self._valid_answer(system, messages, checks)
        log.info("Guion listo: '%s' (%d escenas)", data["title"], len(data["scenes"]))
        log.info("Títulos: %s", " | ".join(data["title_variants"]))
        log.info("Descripción: %s", data["description"].replace("\n", " / "))
        log.info("Narración: %s", " ".join(s["narration"] for s in data["scenes"]))
        return finalize(data, self.cfg["upload"].get("description_footer") or "")
