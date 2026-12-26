"""Fábrica de vídeo: voz, planos, subtítulos, música, render final y validación."""
from __future__ import annotations

import json
import logging
import math
import random
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import tts, visuals
from .config import ROOT, video_size
from .media import MediaError, ffmpeg, probe
from .subtitles import write_subtitles
from .thumbnail import build_thumbnail

log = logging.getLogger("video")

FONT = ROOT / "assets" / "fonts" / "Anton-Regular.ttf"
SHORT_LIMIT = 59.0  # margen para que YouTube nunca lea 60 s o más


@dataclass
class BuiltVideo:
    video: Path
    thumbnail: Path
    srt: Path
    seconds: float
    credits: list[str]


def plan_shots(scene_ends: list[float], total: float, max_shot: float, fps: int) -> list[tuple[int, int]]:
    """[(escena, fotogramas)]. Trabaja en fotogramas enteros para que imagen y voz no se desfasen."""
    shots: list[tuple[int, int]] = []
    start = 0
    for scene, end_seconds in enumerate(scene_ends):
        last = scene == len(scene_ends) - 1
        end = math.ceil(total * fps) if last else round(end_seconds * fps)
        frames = end - start
        if frames <= 0:
            continue
        parts = max(1, math.ceil(frames / (max_shot * fps)))
        edges = [start + round(frames * i / parts) for i in range(parts + 1)]
        shots += [(scene, b - a) for a, b in zip(edges, edges[1:]) if b > a]
        start = end
    return shots


def render_shot(source: Path, kind: str, frames: int, size: tuple[int, int], fps: int, target: Path, index: int) -> None:
    w, h = size
    encode = ["-frames:v", frames, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", 18,
              "-pix_fmt", "yuv420p", "-r", fps, "-video_track_timescale", 15360, target]
    fit = "scale={0}:{1}:force_original_aspect_ratio=increase,crop={0}:{1}"
    if kind == "image":  # Ken Burns; se amplía al doble para que el movimiento no tiemble
        progress = f"on/{max(frames - 1, 1)}"
        zoom = f"1+0.12*{progress}" if index % 2 == 0 else f"1.12-0.12*{progress}"
        pan = "0.35+0.3*" + progress if index % 4 < 2 else "0.65-0.3*" + progress
        ffmpeg("-i", source, "-vf", fit.format(w * 2, h * 2) + f",zoompan=z='{zoom}':x='(iw-iw/zoom)*({pan})':"
               f"y='(ih-ih/zoom)/2':d={frames}:s={w}x{h}:fps={fps},setsar=1", *encode)
        return
    info = probe(source)
    spare = float(info["format"].get("duration", 0)) - frames / fps - 0.2
    offset = round(random.uniform(0, min(spare, 5.0)), 2) if spare > 0 else 0
    ffmpeg("-stream_loop", -1, "-ss", offset, "-i", source, "-vf",
           fit.format(w, h) + f",fps={fps},setsar=1", *encode)


def pick_music(opts: dict[str, Any]) -> Path | None:
    if not opts["enabled"]:
        return None
    tracks = [p for p in sorted((ROOT / opts["folder"]).glob("*")) if p.suffix.lower() in {".mp3", ".m4a", ".wav", ".ogg"}]
    return random.choice(tracks) if tracks else None


def validate_video(path: Path, size: tuple[int, int], expected: float, limit: float | None = None) -> float:
    """Comprueba existencia, pistas, códecs, tamaño, duración, decodificación completa y que haya sonido."""
    if not path.exists() or path.stat().st_size < 50_000:
        raise MediaError("El MP4 no existe o está vacío")
    info = probe(path)
    streams = {s["codec_type"]: s for s in info["streams"]}
    if set(streams) != {"video", "audio"}:
        raise MediaError(f"Pistas inesperadas: {sorted(streams)}")
    video, audio = streams["video"], streams["audio"]
    if (video["codec_name"], audio["codec_name"]) != ("h264", "aac"):
        raise MediaError(f"Códecs inesperados: {video['codec_name']} + {audio['codec_name']}")
    if (video["width"], video["height"]) != size:
        raise MediaError(f"Resolución inesperada: {video['width']}x{video['height']}")
    seconds = float(info["format"]["duration"])
    lengths = (seconds, float(video["duration"]), float(audio["duration"]))
    if any(abs(value - expected) > 0.5 for value in lengths):
        raise MediaError(f"Duraciones {lengths}; se esperaban {expected:.2f} s")
    if limit and seconds > limit + 0.5:
        raise MediaError(f"El Short dura {seconds:.1f} s")
    report = ffmpeg("-xerror", "-v", "info", "-i", path, "-af", "volumedetect", "-f", "null", "-")
    volume = re.search(r"mean_volume: (-?[\d.]+|-inf) dB", report)
    if not volume or float(volume.group(1)) < -50:
        raise MediaError("La pista de audio está en silencio")
    return seconds


def build_video(script: dict[str, Any], cfg: dict[str, Any], output: Path, workdir: Path) -> BuiltVideo:
    output.mkdir(parents=True, exist_ok=True)
    workdir.mkdir(parents=True, exist_ok=True)
    size, fps = video_size(cfg), cfg["render"]["fps"]
    form = cfg["content"]["format"]
    limit = SHORT_LIMIT if form == "short" else None

    narration = tts.build_narration([s["narration"] for s in script["scenes"]], cfg["voice"], workdir,
                                    max_seconds=limit - 0.6 if limit else None)
    total = narration.seconds + 0.4
    log.info("Voz lista: %.1f s, %d palabras", narration.seconds, len(narration.words))

    library = visuals.VisualLibrary(cfg["visuals"], size, workdir)
    shots = plan_shots(narration.scene_ends, total, cfg["visuals"]["max_shot_seconds"][form], fps)
    segments = []
    for i, (scene, frames) in enumerate(shots):
        segment = workdir / f"plano_{i:03d}.mp4"
        query = script["scenes"][scene]["visual_query"]
        for _ in range(3):  # si un clip está corrupto se prueba con otro
            source, kind = library.get(query, i)
            try:
                render_shot(source, kind, frames, size, fps, segment, i)
                break
            except MediaError as exc:
                log.warning("Clip defectuoso en el plano %d: %s", i, str(exc)[-150:].strip())
            finally:
                source.unlink(missing_ok=True)  # el disco del runner es limitado
        else:
            library.generated += 1
            source = visuals.make_background(workdir / f"fondo_{i:03d}.png", size, str(i))
            render_shot(source, "image", frames, size, fps, segment, i)
        segments.append(segment)
    if cfg["visuals"]["provider"] != "offline" and library.generated > len(shots) * 0.4:
        raise MediaError(f"{library.generated} de {len(shots)} planos sin clip real: calidad insuficiente")
    log.info("%d planos renderizados (%d con fondo propio)", len(shots), library.generated)

    write_subtitles(narration.words, cfg, size, workdir)
    (workdir / "fonts").mkdir(exist_ok=True)
    shutil.copy(FONT, workdir / "fonts" / FONT.name)
    (workdir / "planos.txt").write_text("".join(f"file '{s.name}'\n" for s in segments), encoding="utf-8")

    # Rutas relativas con cwd=workdir: evita escapar ':' y '\' en los filtros de FFmpeg.
    inputs: list[Any] = ["-f", "concat", "-safe", 0, "-i", "planos.txt", "-i", narration.audio.name]
    finish = f"loudnorm=I={cfg['render']['loudness_lufs']}:TP=-1.5:LRA=11,aresample=48000,apad,atrim=0:{total:.3f}[a]"
    burn = "ass=subtitulos.ass:fontsdir=fonts" if cfg["subtitles"]["enabled"] else "null"
    graph = f"[0:v]{burn},format=yuv420p[v];"
    music = pick_music(cfg["music"])
    if music:
        log.info("Música de fondo: %s", music.name)
        inputs += ["-stream_loop", -1, "-i", music.resolve()]
        graph += (f"[1:a]aformat=channel_layouts=stereo,apad=pad_dur=1,asplit[voz][guia];"
                  f"[2:a]aformat=channel_layouts=stereo,aresample=48000,volume={cfg['music']['volume_db']}dB,"
                  f"atrim=0:{total:.3f},afade=t=in:d=0.5,afade=t=out:st={max(total - 1.5, 0):.3f}:d=1.5[m];"
                  f"[m][guia]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[baja];"
                  f"[voz][baja]amix=inputs=2:duration=first:normalize=0,{finish}")
    else:
        graph += f"[1:a]aformat=channel_layouts=stereo,{finish}"
    final = output / "video.mp4"
    ffmpeg(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
           "-preset", cfg["render"]["preset"], "-crf", cfg["render"]["crf"], "-profile:v", "high", "-r", fps,
           "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", final.resolve(), cwd=workdir)
    seconds = validate_video(final, size, total, limit)
    log.info("MP4 validado: %.1f s, %.1f MB", seconds, final.stat().st_size / 1e6)

    # Fotograma limpio, sin subtítulos, para la miniatura.
    frame = workdir / "fotograma.png"
    ffmpeg("-i", segments[min(1, len(segments) - 1)], "-frames:v", 1, frame)
    thumbnail = build_thumbnail(frame, script["thumbnail_text"], FONT, output / "miniatura.jpg")
    srt = Path(shutil.copy(workdir / "subtitulos.srt", output / "subtitulos.srt"))
    credits = sorted(set(library.credits.values()))
    (output / "creditos.json").write_text(json.dumps(credits, ensure_ascii=False, indent=2), encoding="utf-8")
    return BuiltVideo(final, thumbnail, srt, seconds, credits)
