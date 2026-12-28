"""Narrador expresivo: voz de Gemini (plan gratuito) que interpreta el texto entero de un tirón.

La API no dice cuándo suena cada palabra, así que después se escucha el audio con Whisper (local y gratuito) y se
empareja con el guion: así cada plano y cada subtítulo caen en su sitio.
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import json
import logging
import os
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

from .config import ROOT, require_env
from .media import MediaError, duration, ffmpeg

log = logging.getLogger("narrador")

API = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
PAUSES = {"short": " <short pause> ", "long": " <long pause> "}


def _voice_day() -> str:
    """Día del cupo: se renueva a medianoche en el Pacífico, las 09:00 en España."""
    return datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()


def note_use(model: str = "", exhausted: bool = False) -> None:
    """Lleva la cuenta de las narraciones del día, para el panel y para no intentarlo en balde. Un archivo por trabajo."""
    path = ROOT / "state" / f"voz_{os.environ.get('VOZ', 'local')}.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if data.get("dia") != _voice_day():
        data = {"dia": _voice_day(), "usos": {}, "agotada": False}
    if model:
        data["usos"][model] = data["usos"].get(model, 0) + 1
    data["agotada"] = data["agotada"] or exhausted
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")


class NarratorUnavailable(MediaError):
    """Sin cupo o sin servicio: hay que usar la voz de reserva en todo el vídeo."""


@dataclass
class Take:
    audio: Path
    words: list[tuple[str, float, float]]  # palabra del guion, inicio y fin
    ends: list[float]                       # segundo en que termina cada texto


def _plain(word: str) -> str:
    text = unicodedata.normalize("NFD", word.lower())
    return re.sub(r"[^a-z0-9]", "", text.replace("n\u0303", "n"))


def align(texts: list[str], heard: list[tuple[str, float, float]], seconds: float) -> tuple[list[tuple[str, float, float]], list[float], float]:
    """Empareja el guion con lo que se ha oído. Devuelve (palabras, final de cada texto, parte emparejada)."""
    script = [(w, i) for i, text in enumerate(texts) for w in text.split() if re.search(r"\w", w)]
    a, b = [_plain(w) for w, _ in script], [_plain(w) for w, _, _ in heard]
    times: list[tuple[float, float] | None] = [None] * len(script)
    matched = 0
    for block in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(block.size):
            times[block.a + k] = heard[block.b + k][1:]
            matched += 1
    i = 0
    while i < len(times):  # las palabras no reconocidas se reparten en el hueco entre sus vecinas
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(times) and times[j] is None:
            j += 1
        start = times[i - 1][1] if i else 0.0
        end = times[j][0] if j < len(times) else seconds
        step = max(end - start, 0.0) / (j - i)
        for k in range(i, j):
            times[k] = (start + step * (k - i), start + step * (k - i + 1))
        i = j
    words = [(w, *t) for (w, _), t in zip(script, times)]
    ends = []
    for index in range(len(texts)):
        last = max(k for k, (_, i) in enumerate(script) if i <= index)
        after = words[last + 1][1] if last + 1 < len(words) else seconds
        # El cambio de plano cae justo antes de que empiece la frase siguiente.
        ends.append(max(words[last][2], after - 0.12) if last + 1 < len(words) else seconds)
    return words, ends, matched / max(len(script), 1)


class Narrator:
    _whisper: Any = None

    def __init__(self, opts: dict[str, Any], sleep: Any = time.sleep):
        self.opts, self.models, self.sleep = opts, list(opts["models"]), sleep
        self.key = require_env("GEMINI_API_KEY")

    def _speak(self, model: str, text: str) -> bytes:
        body = {"contents": [{"role": "user", "parts": [{"text": text, "speechMetadata": {"style": self.opts["style"]}}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"voiceConfig": {"voice": self.opts["voice"]}}}}
        response = requests.post(API.format(model), json=body, timeout=400,
                                 headers={"x-goog-api-key": self.key})
        if response.status_code != 200:
            raise _Rejected(response.status_code, response.text)
        try:
            candidate = response.json()["candidates"][0]
            return base64.b64decode(candidate["content"]["parts"][0]["inlineData"]["data"])
        except (KeyError, IndexError, ValueError) as exc:
            raise _Rejected(500, f"respuesta sin audio: {response.text[:200]}") from exc

    def kept(self, text: str) -> Path | None:
        """Dónde se guarda esta narración: si hay que rehacer el vídeo, la voz no se vuelve a gastar."""
        folder = os.environ.get("VOZ_GUARDADA")
        name = hashlib.sha256(f"{self.opts['voice']}|{self.opts['style']}|{text}".encode()).hexdigest()[:24]
        return Path(folder) / f"{name}.flac" if folder else None

    def _listen(self, audio: Path) -> list[tuple[str, float, float]]:
        if Narrator._whisper is None:
            from faster_whisper import WhisperModel
            Narrator._whisper = WhisperModel(self.opts["whisper"], device="cpu", compute_type="int8")
        import numpy
        plain = audio.with_suffix(".f32")  # se decodifica con FFmpeg: así no depende de la versión de PyAV
        ffmpeg("-i", audio, "-ar", 16000, "-ac", 1, "-f", "f32le", plain)
        sound = numpy.fromfile(plain, dtype=numpy.float32)
        plain.unlink()
        segments, _ = Narrator._whisper.transcribe(sound, language="es", word_timestamps=True, beam_size=2,
                                                   condition_on_previous_text=False)
        return [(w.word.strip(), w.start, w.end) for s in segments for w in s.words]

    def tell(self, texts: list[str], pauses: list[str], target: Path) -> Take:
        """Narra los textos seguidos; `pauses[i]` es la pausa que va detrás de cada uno ('', 'short' o 'long')."""
        text = "".join(t.replace("<", "").replace(">", "") + PAUSES.get(p, " ") for t, p in zip(texts, pauses)).strip()
        text = re.sub(r"(\s*<\w+ pause>)+$", "", text)
        failures = 0
        while self.models:
            model = self.models[0]
            try:
                raw = target.with_suffix(".crudo.wav")
                kept = self.kept(text)
                if kept and kept.exists():
                    log.info("Voz ya grabada: no gasta cupo")
                    ffmpeg("-i", kept, "-ar", 48000, "-ac", 1, target)
                else:
                    raw.write_bytes(self._speak(model, text))
                    note_use(model)
                    ffmpeg("-i", raw, "-ar", 48000, "-ac", 1, target)
                    raw.unlink()
                try:
                    heard = self._listen(target)
                except Exception as exc:  # sin Whisper se reparte el tiempo por igual entre las palabras
                    log.warning("No se ha podido reconocer el audio (%s): tiempos aproximados", exc)
                    heard = []
                words, ends, matched = align(texts, heard, duration(target))
                if not heard:
                    matched = 1.0
                if matched >= self.opts["min_match"]:
                    if kept and not kept.exists():
                        kept.parent.mkdir(parents=True, exist_ok=True)
                        ffmpeg("-i", target, "-c:a", "flac", kept)
                    log.info("%s: %.1f s, %d palabras, %.0f %% reconocidas", model, duration(target), len(words), matched * 100)
                    self.sleep(self.opts["wait_seconds"])  # el plan gratuito admite 3 peticiones por minuto
                    return Take(target, words, ends)
                log.warning("%s: la voz no sigue el guion (%.0f %%)", model, matched * 100)
                failures += 1
            except _Rejected as exc:
                found = re.findall(r'"(?:quotaId|quotaValue|retryDelay)": "([^"]+)"', str(exc))
                limit = " · ".join(dict.fromkeys(found))
                log.warning("%s: error %s %s", model, exc.code, (limit or str(exc)[:160]).replace(self.key, "***"))
                if exc.code in (400, 401, 403, 404) or (exc.code == 429 and re.search(r"per\s*day", str(exc), re.I)):
                    failures = 99
                else:
                    failures += 1
            except requests.RequestException as exc:
                log.warning("%s: fallo de red (%s)", model, type(exc).__name__)
                failures += 1
            if failures >= 3:
                self.models.pop(0)
                failures = 0
            self.sleep(self.opts["wait_seconds"] * max(failures, 0.1))
        note_use(exhausted=True)
        raise NarratorUnavailable("El narrador expresivo no está disponible hoy")


class _Rejected(RuntimeError):
    def __init__(self, code: int, text: str):
        super().__init__(re.sub(r"\s+", " ", text))
        self.code = code


def build_narrator(opts: dict[str, Any]) -> Narrator | None:
    return Narrator(opts["narrator"]) if opts["provider"] == "narrador" else None
