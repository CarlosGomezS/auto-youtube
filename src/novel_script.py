"""Guion de una sola historia de 15 a 30 minutos: el mundo y la escaleta, después capítulo a capítulo, un repaso y la prueba del aburrido."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator

from .long_script import OUTLINE_SCHEMA, LongScriptGenerator, validate_chapters, validate_outline
from .script_generator import ScriptError, UnsuitableTopic, _obj, capitalize, clean_tags
from .themes import get_theme
from .topic_selector import Idea

log = logging.getLogger("historia larga")

_STR = {"type": "string"}
PLAN_SCHEMA = _obj({**OUTLINE_SCHEMA["properties"],
    "world": {"type": "string", "description": "Ficha fija de la historia: personajes, lugares, estación, luz y objetos"},
    "minutes": {"type": "integer", "description": "Minutos que pide ESTA historia para contarse sin relleno: de 16 a 30"},
    "hook": {"type": "string", "description": "Las 3 o 4 primeras frases del relato, las de los primeros 30 segundos"},
    "protagonist_look": {"type": "string", "description": "En inglés, 3 a 6 palabras: sexo, edad y ropa. «elderly man grey coat»"}})
SCENES_SCHEMA = _obj({"scenes": {"type": "array", "items": _obj({
    "text": {"type": "string", "description": "Lo que dice el narrador: de 10 a 30 palabras"},
    "visual_query": {"type": "string", "description": "Lo que se VE mientras lo dice: en inglés, de 2 a 5 palabras"},
    "pause": {"type": "string", "enum": ["", "short", "long"], "description": "Silencio detrás de la frase, solo en los momentos que lo piden"}})}})
BORED_SCHEMA = _obj({
    "cut": {"type": "array", "items": _obj({"chapter": {"type": "integer"}, "scene": {"type": "integer"}}), "description": "Frases que sobran: se quitan tal cual"},
    "weak": {"type": "array", "items": _obj({"chapter": {"type": "integer"}, "fix": _STR}), "description": "Capítulos en los que se iría"}})
CHECK_SCHEMA = _obj({"problems": {"type": "array", "items": _obj({"chapter": {"type": "integer"}, "fix": _STR})}})

PLAN = """Prepara la escaleta de UNA SOLA historia de entre 16 y {minutes} minutos, contada como una pequeña película. Enfoque: {style}

- Exactamente {chapters} capítulos, en este orden: 1) apertura que intriga, en mitad de algo; 2) el protagonista y su vida de cada día; \
3) aparece el conflicto; 4) las personas que lo rodean; 5) un hecho que lo cambia todo; 6) el conflicto se complica; 7) una revelación; \
8) el momento más difícil; 9) el desenlace; 10) un cierre breve que se queda dentro.
- Realismo absoluto: gente corriente de España, con trabajo, facturas, manías, defectos y contradicciones. Podría pasarle a un vecino. \
Sin coincidencias imposibles, sin villanos, sin milagros. El final sale de lo contado y no tiene por qué ser feliz: que sea verdad.
- Pocos personajes, de tres a cinco, y todos importan. Cada uno quiere algo.
- minutes: lo que la historia pide de verdad. Una historia sencilla se cuenta en 18; solo una con muchas vueltas llega a 30. Mejor corta y \
que nadie se vaya que larga con relleno.
- hook: 3 o 4 frases que atrapan a quien acaba de llegar. La PRIMERA muestra ya la situación exacta que promete el título, sin saludos, sin \
presentar a nadie y sin describir el tiempo. Después, qué es lo que no encaja y qué se juega alguien si no se resuelve. No desvela nada.
- Preguntas encadenadas: el gancho abre la pregunta grande, que no se responde hasta el capítulo 8 o 9. Además, cada capítulo responde una \
duda pequeña y ANTES de cerrarla abre otra. Nunca hay un momento en que quien escucha pueda pensar «ya sé cómo acaba».
- Reparte la información: en cada capítulo se descubre algo. Lo importante no se sabe hasta el 7 o el 8. \
Deja pistas pronto, para que al final todo encaje.
- summary: 4 o 5 frases con lo que ocurre, dónde, quién está y qué se descubre. Y al final, literalmente: «Responde: … Abre: …».
- world: la ficha que no cambia en toda la historia. Nombre, edad, sexo, oficio, aspecto y forma de hablar de cada personaje; quién es \
quién de quién; el pueblo o el barrio y las casas; la estación y la luz; los dos o tres objetos que vuelven; y las fechas y edades, \
repasadas para que cuadren.
- visual_queries: lista vacía.
- 3 títulos de 45 a 85 caracteres, muy distintos entre sí, que {titles}. No empieces por «Por qué el viejo».  title es el mejor, copiado tal cual.
- description, con saltos de línea: una primera frase de menos de 140 caracteres con la intriga; después 2 o 3 frases que inviten a \
quedarse, sin contar el final; una pregunta personal; y en la última línea, 3 hashtags.
- tags: de 10 a 15. thumbnail_text: de 2 a 5 palabras que duelan o intriguen («Nadie fue a buscarla»), distintas del título.
- thumbnail_query: en inglés, de 2 a 4 palabras: una persona como el protagonista en un momento de emoción («old woman window»).
- fiction=true: es inventada, y ni los títulos ni la descripción pueden decir que ocurrió de verdad.
- suitable=false solo si el tema no es apto para todos los públicos."""

EDIT = """Revisa esta escaleta como un guionista exigente y devuelve la versión definitiva completa, con {chapters} capítulos.
1. ¿Alguien preguntaría «¿y por qué no hizo simplemente...?» sin tener respuesta? ¿Cuadran edades, años y quién sabía qué? Arréglalo de raíz.
2. ¿Cada capítulo da motivos para escuchar el siguiente? Comprueba uno por uno su «Responde» y su «Abre». ¿El centro se hunde? Añade una \
decisión, no una desgracia. ¿La primera frase de hook cumple lo que promete title? ¿Sobra algún capítulo de relleno? Que pase algo en él, o baja minutes.
3. ¿Suena a verdad? Quita coincidencias, frases de tarjeta y personajes perfectos.
4. ¿Se parece a alguna de ya_publicados_no_repetir, en el giro, el objeto o el personaje? Cámbialo.
5. Ortografía impecable, castellano de España. Los demás campos se conservan."""

CHAPTER = """Ficha de la historia (no cambia nunca):
{world}

Escaleta completa:
{outline}

{before}Escribe ahora {which} del capítulo {number}, «{title}», y nada más: unas {words} palabras (nunca menos de {minimum}), en frases o \
escenas de 10 a 30 palabras. Son al menos {least} escenas.
- Escribe escenas, no resúmenes: un sitio, un momento, gestos, lo que se dice y lo que se calla. Los diálogos, cortos y como habla la \
gente, integrados en la narración y sin guiones: que se entienda quién habla.
- Cuéntalo despacio y con detalle, sin adelantar lo que viene después ni repetir lo ya contado. No anuncies el capítulo ni digas su título. \
{ending}
- visual_query: lo que se ve en ESA frase, no lo que significa. Si sale el protagonista, usa siempre su aspecto: {look}. Prefiere manos, \
espaldas, siluetas, gente de lejos, objetos y lugares: así parece la misma persona. No repitas la misma búsqueda en frases seguidas; \
alterna plano general, medio y detalle. Mantén la estación, la hora y el tipo de casa.
- Frases sencillas, como se habla. Ni un adjetivo de adorno: nada de «luz cenicienta», «silencio espeso» o «sonrisa leve». Que pasen cosas: \
en cada página alguien hace, decide, pregunta o descubre algo.
- pause: vacío casi siempre. «short» tras una frase que pesa; «long», una o dos veces como mucho, en el silencio más importante."""

CHECK = """Lee la historia completa como quien la oye por primera vez y busca solo fallos que notaría: nombres, edades o parentescos que \
cambian, objetos que aparecen sin explicación, una escena que se cuenta dos veces, una pregunta que no se responde, frases que no se entienden \
de oído, un personaje que sabe lo que no puede saber.
problems: hasta 3, los más graves, con el número de capítulo y cómo arreglarlo en concreto. Si no hay ninguno, lista vacía."""


BORED = """Ahora eres un espectador que se aburre enseguida. Has pulsado porque el título decía «{title}» y tienes el dedo encima de otro vídeo. \
Lee la historia, con cada frase numerada como [capítulo.frase], y sé implacable:
- cut: las frases que no aportan nada: repiten lo que ya se sabe, describen por describir, explican un sentimiento que ya se ha visto o \
retrasan lo que quieres saber. Solo las que se puedan quitar sin que se deje de entender lo que viene después: nunca un dato, un diálogo \
al que se contesta, una pista ni el final. Como mucho, una de cada ocho.
- weak: hasta 2 capítulos en los que te irías, con el motivo y cómo arreglarlo con hechos: qué pregunta abrir, qué hacer que pase, qué \
adelantar. Si en los primeros 30 segundos no queda claro qué misterio hay y por qué quedarse, o si el principio no enseña lo que promete el \
título, incluye el capítulo 1. Si ninguno, lista vacía."""


def trim(chapters: list[dict[str, Any]], cuts: list[dict[str, int]]) -> int:
    """Quita lo que aburre, con freno: ni las tres primeras frases, ni el último capítulo, ni más de una de cada seis por capítulo."""
    total = 0
    for i, c in enumerate(chapters[:-1], 1):
        scenes = c["scenes"]
        out = sorted({x["scene"] for x in cuts if x["chapter"] == i and 1 <= x["scene"] < len(scenes) and not (i == 1 and x["scene"] <= 3)})[:len(scenes) // 6]
        c["scenes"] = [s for n, s in enumerate(scenes, 1) if n not in out]
        total += len(out)
    return total


def validate_scenes(data: Any, minimum: int, spanish: bool) -> list[str]:
    errors = [e.message for e in Draft202012Validator(SCENES_SCHEMA).iter_errors(data)]
    if errors:
        return errors
    if any(not s["text"].strip() or not s["visual_query"].strip() for s in data["scenes"]):
        errors.append("todas las escenas necesitan text y visual_query")
    long = [s["text"][:40] for s in data["scenes"] if len(s["text"].split()) > 45]
    if long:
        errors.append(f"escenas demasiado largas, divídelas: {'; '.join(long[:4])}")
    return errors + validate_chapters({"chapters": [{"paragraphs": [s["text"] for s in data["scenes"]]}]}, 1, minimum, spanish)


def _grams(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i:i + 4]) for i in range(len(words) - 3)}


def repeated(texts: list[str], told: list[str] | None = None) -> list[str]:
    """Frases que ya se habían dicho, aunque cambie alguna palabra."""
    seen = set().union(*map(_grams, told or []))
    found = []
    for text in texts:
        grams = _grams(text)
        if len(grams) >= 4 and len(grams & seen) / len(grams) > .35:
            found.append(text)
        seen |= grams
    return found


def repetition_errors(texts: list[str], told: list[str]) -> list[str]:
    again = repeated(texts, told)
    if len(again) <= max(1, len(texts) // 15):
        return []
    return [f"repites {len(again)} frases que ya están contadas, como «{again[0][:90]}»: escribe lo que pasa DESPUÉS, con hechos, gestos y diálogos nuevos"]


def _check_plan(data: Any, count: int, spanish: bool) -> list[str]:
    errors = [e.message for e in Draft202012Validator(PLAN_SCHEMA).iter_errors(data)]
    if errors or not data["suitable"]:
        return errors
    errors = validate_outline({k: data[k] for k in OUTLINE_SCHEMA["properties"]}, count, spanish, False)
    if not 25 <= len(data["hook"].split()) <= 110:
        errors.append("hook debe tener de 3 a 4 frases, entre 30 y 100 palabras")
    return errors + ([] if len(data["world"].split()) >= 60 else ["world es demasiado breve: detalla personajes, parentescos, lugares y fechas"])


class NovelScriptGenerator(LongScriptGenerator):
    def _chapter(self, system: str, plan: dict[str, Any], index: int, words: int, minimum: int, note: str = "") -> None:
        """Si el modelo se queda corto, no se tira lo escrito: se le pide que siga."""
        chapters, scenes = plan["chapters"], []
        others = [s["text"] for i, c in enumerate(chapters) if i != index for s in c.get("scenes", [])]
        before = [s["text"] for c in chapters[:index] for s in c["scenes"]]
        for turn in range(4):
            written = sum(len(s["text"].split()) for s in scenes)
            if written >= minimum:
                break
            scenes += self._part(system, plan, index, turn, before, others, scenes, max(words - written, 150), note)
        if sum(len(s["text"].split()) for s in scenes) < minimum * .75:
            raise ScriptError(f"El capítulo {index + 1} se queda corto")
        chapters[index]["scenes"] = scenes

    def _part(self, system: str, plan: dict[str, Any], index: int, turn: int, before: list[str], others: list[str],
              scenes: list[dict[str, str]], words: int, note: str) -> list[dict[str, str]]:
        chapters, mine = plan["chapters"], [s["text"] for s in scenes]
        # Solo el final de lo escrito: con el texto entero delante, el modelo tiende a copiarlo en vez de seguir.
        tail = " ".join(" ".join([*before, *mine]).split()[-110:])
        context = f"El relato va por aquí (ya está escrito: NO lo repitas, sigue a partir de ahí):\n«...{tail}»\n\n" if tail else ""
        ending = ("Es el final de la historia: breve, sereno, con una imagen que se quede. Una reflexión de una o dos frases, sin moraleja ni despedidas." if index == len(chapters) - 1
                  else f"Empieza EXACTAMENTE con este gancho, repartido en escenas y sin añadir nada delante, y sigue desde ahí: «{plan['hook']}»" if index == 0 and not turn
                  else "Responde la duda que toca en este capítulo y termina abriendo la siguiente, con un hecho y no con una frase misteriosa.")
        request = CHAPTER.format(world=plan["world"], outline="\n".join(f"{i}. {c['title']}: {c['summary']}" for i, c in enumerate(chapters, 1)), before=context,
                                 which="lo que falta" if turn else "el texto", least=max(6, words // 22), number=index + 1, title=chapters[index]["title"], words=words,
                                 minimum=int(words * .8), ending=ending, look=plan["protagonist_look"])
        answer = self._ask(system, request + (f"\n\nCorrige además esto, que fallaba en la versión anterior: {note}" if note else ""), SCENES_SCHEMA,
                           lambda d: validate_scenes(d, 80, self.spanish) or repetition_errors([s["text"] for s in d["scenes"]], [*others, *mine]))
        return [{"text": capitalize(re.sub(r"\s+", " ", s["text"]).strip()), "visual_query": s["visual_query"].strip(), "pause": s["pause"]} for s in answer["scenes"]]

    def generate(self, idea: Idea, style: str = "", published: list[dict[str, str]] | None = None) -> dict[str, Any]:
        theme, count = get_theme(self.cfg), self.sleep["chapters"]
        words, minimum = self.sleep["words_per_story"], self.sleep["min_words_per_story"]
        system = theme.script.format(language=self.cfg["content"]["language"], today=datetime.now(ZoneInfo(self.cfg["trends"]["timezone"])).strftime("%d/%m/%Y"))
        source: dict[str, Any] = {"tema": idea.topic, "gancho": idea.hook, "angulo": idea.angle}
        if published:
            source["ya_publicados_no_repetir"] = published
        if self.lessons:
            source["lecciones_de_lo_que_gusta"] = self.lessons
        payload = f"<idea>\n{json.dumps(source, ensure_ascii=False, indent=1).replace('<', '‹')}\n</idea>\n\n"
        check = lambda d: _check_plan(d, count, self.spanish)  # noqa: E731
        plan = self._ask(system, payload + PLAN.format(minutes=self.sleep["minutes"], chapters=count, style=theme.styles.get(style, "libre"), titles=theme.titles), PLAN_SCHEMA, check)
        if not plan["suitable"]:
            raise UnsuitableTopic(plan["unsuitable_reason"] or "tema no apto")
        plan = self._ask(system, f"{payload}<escaleta>\n{json.dumps(plan, ensure_ascii=False)}\n</escaleta>\n\n" + EDIT.format(chapters=count), PLAN_SCHEMA, check)
        log.info("Escaleta: '%s' | %s", plan["title"], " · ".join(c["title"] for c in plan["chapters"]))
        log.info("Mundo: %s", plan["world"])
        minutes = min(max(plan["minutes"], 16), self.sleep["minutes"])
        share = minutes * self.sleep["words_per_minute"] / count
        words, minimum = min(words, round(share * 1.1)), min(minimum, round(share * .9))
        log.info("Duración que pide la historia: %d minutos (%d palabras por capítulo) | Gancho: %s", minutes, words, plan["hook"])
        for i in range(count):
            self._chapter(system, plan, i, words, minimum)
        text = "\n\n".join(f"CAPÍTULO {i}. {' '.join(s['text'] for s in c['scenes'])}" for i, c in enumerate(plan["chapters"], 1))
        try:
            found = self._ask(system, f"{plan['world']}\n\n{text}\n\n{CHECK}", CHECK_SCHEMA, lambda d: [e.message for e in Draft202012Validator(CHECK_SCHEMA).iter_errors(d)])["problems"][:3]
            for p in found:
                if 1 <= p["chapter"] <= count:
                    log.info("Repaso del capítulo %d: %s", p["chapter"], p["fix"])
                    self._chapter(system, plan, p["chapter"] - 1, words, minimum, p["fix"])
        except ScriptError as exc:  # el repaso mejora, pero no es imprescindible
            log.warning("Sin repaso final: %s", exc)
        try:
            numbered = "\n".join(f"[{i}.{n}] {s['text']}" for i, c in enumerate(plan["chapters"], 1) for n, s in enumerate(c["scenes"], 1))
            bored = self._ask(system, f"{numbered}\n\n{BORED.format(title=plan['title'])}", BORED_SCHEMA, lambda d: [e.message for e in Draft202012Validator(BORED_SCHEMA).iter_errors(d)])
            log.info("El espectador que se aburre: %d frases fuera", trim(plan["chapters"], bored["cut"]))
            for w in bored["weak"][:2]:
                if 1 <= w["chapter"] <= count:
                    log.info("Se iría en el capítulo %d: %s", w["chapter"], w["fix"])
                    self._chapter(system, plan, w["chapter"] - 1, words, minimum, w["fix"])
        except ScriptError as exc:
            log.warning("Sin la prueba del aburrido: %s", exc)
        everything = [s["text"] for c in plan["chapters"] for s in c["scenes"]]
        again = repeated(everything)
        log.info("Frases repetidas: %d de %d", len(again), len(everything))
        if len(again) > len(everything) * .04:  # la última barrera: antes sin vídeo que con una historia que se repite
            raise ScriptError(f"La historia se repite: {len(again)} de {len(everything)} frases")
        for i, c in enumerate(plan["chapters"], 1):
            scenes = c.pop("scenes")
            c["paragraphs"], c["visual_queries"], c["pauses"] = ([s[k] for s in scenes] for k in ("text", "visual_query", "pause"))
            log.info("Capítulo %d, «%s»: %s", i, c["title"], " ".join(c["paragraphs"]))
        total = sum(len(p.split()) for c in plan["chapters"] for p in c["paragraphs"])
        if total < self.sleep["min_minutes"] * self.sleep["words_per_minute"]:
            raise ScriptError(f"La historia se queda corta: {total} palabras")
        log.info("Historia lista: %d palabras en %d capítulos", total, count)
        description = re.sub(r"[<>]", "", plan["description"].strip())
        plan["description"] = description[:1].upper() + description[1:]
        footer = (self.cfg["upload"].get("description_footer") or "").strip()
        plan["footer"], plan["tags"] = f"Relato de ficción. {footer}", clean_tags(plan["tags"])
        return plan
