"""Adaptadores de voz. Cada uno sintetiza una escena y devuelve los tiempos de cada palabra."""
from __future__ import annotations

import asyncio
import base64
import logging
import re
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Protocol

from .config import require_env
from .media import MediaError, duration, ffmpeg, request
from .narrator import Narrator, NarratorUnavailable

log = logging.getLogger("voz")


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


class TTSProvider(Protocol):
    def synthesize(self, text: str, target: Path) -> list[Word]:
        """Escribe el audio en `target`. Una lista vacía indica que no hay tiempos reales."""


def estimate_words(text: str, seconds: float) -> list[Word]:
    """Reparto proporcional a la longitud, para voces que no informan de los tiempos."""
    tokens = text.split()
    weights = [len(t) + 2 + (4 if t[-1] in ".,;:?!…" else 0) for t in tokens]
    total, clock, words = sum(weights) or 1, 0.0, []
    for token, weight in zip(tokens, weights):
        span = seconds * weight / total
        words.append(Word(token, clock, clock + span))
        clock += span
    return words


def restore_punctuation(text: str, words: list[Word]) -> list[Word]:
    """Recupera signos y mayúsculas del guion si el número de palabras coincide."""
    tokens = [t for t in text.split() if re.search(r"\w", t)]
    return [replace(w, text=t) for w, t in zip(words, tokens)] if len(tokens) == len(words) else words


class EdgeTTS:
    """Voces neuronales de Microsoft Edge: gratis y sin clave (servicio no oficial)."""

    def __init__(self, opts: dict[str, Any]):
        self.voice, self.rate, self.pitch = opts["edge_voice"], opts["edge_rate"], opts["edge_pitch"]

    async def _stream(self, text: str, target: Path) -> list[Word]:
        import edge_tts
        words: list[Word] = []
        with open(target, "wb") as fh:
            async for chunk in edge_tts.Communicate(text, self.voice, rate=self.rate, pitch=self.pitch,
                                                    boundary="WordBoundary").stream():
                if chunk["type"] == "audio":
                    fh.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":  # unidades de 100 ns
                    start = chunk["offset"] / 1e7
                    words.append(Word(chunk["text"], start, start + chunk["duration"] / 1e7))
        return words

    def synthesize(self, text: str, target: Path) -> list[Word]:
        for attempt in range(4):
            try:
                return asyncio.run(self._stream(text, target))
            except Exception as exc:  # errores de red y del protocolo no documentado
                if attempt == 3:
                    raise MediaError(f"edge-tts no responde: {exc}") from exc
                log.warning("edge-tts ha fallado (%s); reintento", type(exc).__name__)
                time.sleep(3 * 2 ** attempt)
        return []


class OpenAITTS:
    def __init__(self, opts: dict[str, Any]):
        self.key, self.model, self.voice = require_env("OPENAI_API_KEY"), opts["openai_model"], opts["openai_voice"]

    def synthesize(self, text: str, target: Path) -> list[Word]:
        response = request("POST", "https://api.openai.com/v1/audio/speech", timeout=180,
                           headers={"Authorization": f"Bearer {self.key}"},
                           json={"model": self.model, "voice": self.voice, "input": text, "response_format": "mp3"})
        target.write_bytes(response.content)
        return []


class ElevenLabsTTS:
    def __init__(self, opts: dict[str, Any]):
        self.key, self.voice, self.model = (require_env("ELEVENLABS_API_KEY"), opts["elevenlabs_voice_id"],
                                            opts["elevenlabs_model"])

    def synthesize(self, text: str, target: Path) -> list[Word]:
        data = request("POST", f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice}/with-timestamps", timeout=180,
                       headers={"xi-api-key": self.key}, json={"text": text, "model_id": self.model}).json()
        target.write_bytes(base64.b64decode(data["audio_base64"]))
        align = data.get("alignment")
        return words_from_characters(align) if align else []


def words_from_characters(align: dict[str, list[Any]]) -> list[Word]:
    words: list[Word] = []
    text, start, end = "", 0.0, 0.0
    for char, s, e in zip(align["characters"], align["character_start_times_seconds"], align["character_end_times_seconds"]):
        if char.isspace():
            if text:
                words.append(Word(text, start, end))
            text = ""
            continue
        if not text:
            start = s
        text, end = text + char, e
    return words + ([Word(text, start, end)] if text else [])


class OfflineTTS:
    """Tono de prueba sin red ni claves. Solo para comprobar el montaje: no es una voz."""

    def __init__(self, opts: dict[str, Any]):
        pass

    def synthesize(self, text: str, target: Path) -> list[Word]:
        seconds = max(1.0, len(text.split()) / 2.6)
        ffmpeg("-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}", "-af",
               "tremolo=f=5:d=0.8,volume=0.5", "-c:a", "libmp3lame", target)
        return []


PROVIDERS = {"narrador": EdgeTTS, "edge": EdgeTTS, "openai": OpenAITTS, "elevenlabs": ElevenLabsTTS, "offline": OfflineTTS}


@dataclass
class Narration:
    audio: Path
    words: list[Word]
    scene_ends: list[float]  # segundo en que termina cada escena
    seconds: float


def _speed(seconds: float, limit: float | None) -> float:
    if not limit or seconds <= limit:
        return 1.0
    speed = seconds / limit + 0.002
    if speed > 1.15:
        raise MediaError(f"La narración dura {seconds:.1f} s y el máximo es {limit:.1f} s")
    log.info("Narración de %.1f s: se acelera x%.3f", seconds, speed)
    return speed


def build_narration(scenes: list[str], opts: dict[str, Any], workdir: Path, max_seconds: float | None = None,
                    provider: TTSProvider | None = None) -> Narration:
    """Narrador expresivo si está disponible; si no, escena a escena. Si hace falta, acelera hasta un 15 %."""
    if provider is None and opts["provider"] == "narrador":
        try:
            pauses = ["" for _ in scenes]
            pauses[max(len(scenes) - 2, 0)] = "long"  # un silencio antes de la última frase
            take = Narrator(opts["narrator"], sleep=lambda s: None if s < 5 else time.sleep(s)).tell(scenes, pauses, workdir / "toma.wav")
            speed = _speed(take.ends[-1], max_seconds)
            audio = workdir / "narracion.wav"
            ffmpeg("-i", take.audio, "-af", f"atempo={speed:.5f}", "-ar", 48000, "-ac", 1, audio)
            return Narration(audio, [Word(w, s / speed, e / speed) for w, s, e in take.words],
                             [e / speed for e in take.ends], duration(audio))
        except NarratorUnavailable as exc:
            if not opts["narrator"]["backup_voice"]:
                raise
            log.warning("%s: se usa la voz de reserva", exc)
    provider = provider or PROVIDERS[opts["provider"]](opts)
    gap = float(opts["scene_gap_seconds"])
    words: list[Word] = []
    ends: list[float] = []
    files: list[Path] = []
    clock = 0.0
    for i, text in enumerate(scenes):
        raw, clean = workdir / f"voz_{i:03d}.mp3", workdir / f"voz_{i:03d}.wav"
        timed = provider.synthesize(text, raw)
        if not raw.exists() or raw.stat().st_size < 500:
            raise MediaError(f"La voz de la escena {i + 1} está vacía")
        length = duration(raw)
        if timed:
            timed = restore_punctuation(text, timed)
            length = min(length, timed[-1].end + 0.15)
        else:
            timed = estimate_words(text, length)
        ffmpeg("-i", raw, "-af", f"atrim=0:{length:.3f},apad=pad_dur={gap}", "-ar", 48000, "-ac", 1, clean)
        words += [Word(w.text, clock + w.start, clock + w.end) for w in timed]
        clock += duration(clean)  # medido, no calculado: así no se acumula desfase
        ends.append(clock)
        files.append(clean)

    listing = workdir / "voz.txt"
    listing.write_text("".join(f"file '{f.name}'\n" for f in files), encoding="utf-8")
    speed = _speed(clock, max_seconds)
    if speed > 1:
        words = [Word(w.text, w.start / speed, w.end / speed) for w in words]
        ends = [e / speed for e in ends]
    audio = workdir / "narracion.wav"
    ffmpeg("-f", "concat", "-safe", 0, "-i", listing, "-af", f"atempo={speed:.5f},{opts.get('tone_filter') or 'anull'}", "-ar", 48000, "-ac", 1, audio)
    return Narration(audio, words, ends, duration(audio))
