"""Fábrica de vídeo: voz, planos, subtítulos, música, render final y validación."""
from __future__ import annotations

import json
import logging
import math
import random
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat

from . import tts, visuals
from .config import ROOT, video_size
from .media import MediaError, ffmpeg, probe
from .music_maker import make_music
from .subtitles import write_subtitles
from .thumbnail import build_doll_cover, build_thumbnail
from .visual_match import build_looker, hand_picked, match_scenes

log = logging.getLogger("video")

FONTS = ROOT / "assets" / "fonts"
GRADES = {
    "none": "null",
    # Cálido y suave: sombras levantadas, tonos dorados y bordes algo más oscuros.
    "warm": "eq=contrast=0.97:brightness=0.015:saturation=0.9,colorbalance=rs=.03:bs=-.03:rm=.05:bm=-.05:rh=.03:bh=-.04,vignette=PI/5.5",
    # Como el cálido, pero claro: se ve en el móvil a plena luz. La viñeta apenas se nota.
    "clear": "eq=contrast=1.02:brightness=0.02:saturation=1.0,colorbalance=rs=.02:bs=-.02:rm=.04:bm=-.04:rh=.02:bh=-.03,vignette=PI/9",
    # Nocturno: más oscuro y apagado, para no molestar con la luz apagada.
    "night": "eq=brightness=-0.07:contrast=0.94:saturation=0.8,colorbalance=rm=.03:bm=.02,vignette=PI/4.5",
}
SHORT_LIMIT = 88.0  # YouTube admite Shorts de hasta 3 minutos; 90 s es lo seguro en las tres redes


@dataclass
class BuiltVideo:
    video: Path
    thumbnail: Path
    srt: Path
    seconds: float
    credits: list[str]
    clips: list[str] = field(default_factory=list)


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


def fit_shots(shots: list[tuple[int, int]], approved: dict[int, list[Any]], longest: int) -> list[tuple[int, int]]:
    """No más planos por frase que imágenes que encajan: mejor un plano bueno más largo que uno cualquiera de relleno."""
    if len(approved) < 5:
        return shots
    result: list[tuple[int, int]] = []
    for scene in dict.fromkeys(s for s, _ in shots):
        parts = [f for s, f in shots if s == scene]
        frames = sum(parts)
        count = min(len(parts), max(len(approved.get(scene, [])), math.ceil(frames / longest), 1))
        edges = [round(frames * i / count) for i in range(count + 1)]
        result += [(scene, b - a) for a, b in zip(edges, edges[1:])]
    return result


def render_shot(source: Path, kind: str, frames: int, size: tuple[int, int], fps: int, target: Path, index: int,
                look: str = "null") -> None:
    w, h = size
    encode = ["-frames:v", frames, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", 18,
              "-pix_fmt", "yuv420p", "-r", fps, "-video_track_timescale", 15360, target]
    fit = "scale={0}:{1}:force_original_aspect_ratio=increase,crop={0}:{1}"
    if kind == "image":  # Ken Burns; se amplía al doble para que el movimiento no tiemble
        progress = f"on/{max(frames - 1, 1)}"
        zoom = f"1+0.12*{progress}" if index % 2 == 0 else f"1.12-0.12*{progress}"
        pan = "0.35+0.3*" + progress if index % 4 < 2 else "0.65-0.3*" + progress
        ffmpeg("-i", source, "-vf", fit.format(w * 2, h * 2) + f",zoompan=z='{zoom}':x='(iw-iw/zoom)*({pan})':"
               f"y='(ih-ih/zoom)/2':d={frames}:s={w}x{h}:fps={fps},setsar=1,{look}", *encode)
        return
    info = probe(source)
    spare = float(info["format"].get("duration", 0)) - frames / fps - 0.2
    offset = round(random.uniform(0, min(spare, 5.0)), 2) if spare > 0 and not source.name.startswith("propio") else 0  # los clips propios, desde el principio
    push = ""
    if source.name.startswith("propio"):  # la cámara se acerca o se aleja muy despacio
        step = f"on/{max(frames - 1, 1)}"
        push = f",zoompan=z='{'1+0.07*' + step if index % 2 == 0 else '1.07-0.07*' + step}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*0.4':d=1:s={w}x{h}:fps={fps}"
    loop, pace = ["-stream_loop", -1], ""
    length = float(info["format"].get("duration", 0))
    if source.name.startswith("propio") and length >= 4.4:  # un gesto de principio a fin: se ajusta a la frase, no se repite
        loop, pace = [], f"setpts={min(1.8, max(.7, frames / fps / length)):.3f}*PTS,tpad=stop_mode=clone:stop_duration=60,"
    ffmpeg(*loop, "-ss", offset, "-i", source, "-vf", pace +
           fit.format(w, h) + f",fps={fps}{push},setsar=1,{look}", *encode)


def lift(luma: float, wanted: float = 75.0, most: float = 1.6) -> str:
    """Filtro que aclara un plano oscuro (luz media de 0 a 255) sin quemar las luces. Los que ya se ven bien no se tocan."""
    if luma >= wanted:
        return "null"
    gamma = math.log(max(luma, 4) / 255) / math.log(wanted / 255)
    if gamma < 1.12:
        return f"eq=gamma={gamma:.3f}"
    # Después se devuelven los negros a su sitio: aclarar sin ellos deja la imagen gris.
    return f"eq=gamma={min(gamma, most):.3f},curves=all='0/0 0.09/0.035 0.3/0.3 1/1'"


def brightness(source: Path, kind: str, workdir: Path, name: str) -> float:
    """Luz media de una foto o de un instante del vídeo. Si no se puede medir, se da por buena."""
    sample = workdir / f"luz_{name}.png"
    try:
        ffmpeg(*(["-ss", 1] if kind == "video" else []), "-i", source, "-frames:v", 1, "-vf", "scale=160:-2", sample)
        with Image.open(sample) as image:
            return ImageStat.Stat(image.convert("L")).mean[0]
    except (MediaError, OSError):
        return 255.0
    finally:
        sample.unlink(missing_ok=True)


def get_music(opts: dict[str, Any], seconds: float, seed: str, workdir: Path) -> Path | None:
    """Tus pistas, si hay; si no, una pieza original compuesta para este vídeo."""
    if not opts["enabled"]:
        return None
    tracks = [p for p in sorted((ROOT / opts["folder"]).glob("*")) if p.suffix.lower() in {".mp3", ".m4a", ".wav", ".ogg"}]
    if tracks:
        return random.choice(tracks)
    if opts["compose"]:
        try:
            return make_music(seconds, seed, workdir, palette=opts.get("palette", "piano y cuerdas"))
        except MediaError as exc:
            log.warning("No se ha podido componer la música: %s", exc)
    return None


def crossfade_graph(frames: list[int], overlap: int, fps: int) -> str:
    """Encadena los planos con fundidos. Cada plano menos el último trae `overlap` fotogramas de más."""
    if len(frames) == 1:
        return "[0:v]null[seq]"
    parts, label, start = [], "[0:v]", 0
    for i in range(1, len(frames)):
        start += frames[i - 1]
        out = "[seq]" if i == len(frames) - 1 else f"[x{i}]"
        parts.append(f"{label}[{i}:v]xfade=transition=fade:duration={overlap / fps:.5f}:offset={start / fps:.5f}{out}")
        label = out
    return ";".join(parts)


def validate_video(path: Path, size: tuple[int, int], expected: float, limit: float | None = None,
                   tolerance: float = 0.5) -> float:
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
    if any(abs(value - expected) > tolerance for value in lengths):
        raise MediaError(f"Duraciones {lengths}; se esperaban {expected:.2f} s")
    if limit and seconds > limit + 0.5:
        raise MediaError(f"El Short dura {seconds:.1f} s")
    report = ffmpeg("-xerror", "-v", "info", "-i", path, "-af", "volumedetect", "-f", "null", "-")
    volume = re.search(r"mean_volume: (-?[\d.]+|-inf) dB", report)
    if not volume or float(volume.group(1)) < -50:
        raise MediaError("La pista de audio está en silencio")
    return seconds


def build_video(script: dict[str, Any], cfg: dict[str, Any], output: Path, workdir: Path,
                narration: tts.Narration | None = None) -> BuiltVideo:
    """Con `narration` se usa una voz ya grabada, sin límite de duración."""
    output.mkdir(parents=True, exist_ok=True)
    workdir.mkdir(parents=True, exist_ok=True)
    size, fps = video_size(cfg), cfg["render"]["fps"]
    form = cfg["content"]["format"]
    limit = SHORT_LIMIT if form == "short" and not narration else None
    tail = float(cfg["render"]["tail_seconds"])  # respiro final para que la música termine

    narration = narration or tts.build_narration([s["narration"] for s in script["scenes"]], cfg["voice"], workdir,
                                    max_seconds=limit - tail - 0.2 if limit else None)
    total = math.ceil((narration.seconds + tail) * fps) / fps
    log.info("Voz lista: %.1f s, %d palabras", narration.seconds, len(narration.words))

    library = visuals.VisualLibrary(cfg["visuals"], size, workdir)
    if cfg["visuals"]["provider"] == "pixabay" and all(s.get("clips") for s in script["scenes"]):
        hand_picked(library, [s["clips"] for s in script["scenes"]])
    else:
        match_scenes(build_looker(cfg), library, [(s["narration"], s["visual_query"]) for s in script["scenes"]], cfg["visuals"]["match"])
    shots = plan_shots(narration.scene_ends, total, cfg["visuals"]["max_shot_seconds"][form], fps)
    shots = fit_shots(shots, library.chosen, round(8 * fps))
    overlap = round(float(cfg["render"]["crossfade_seconds"]) * fps)
    segments = []
    for i, (scene, planned) in enumerate(shots):
        segment = workdir / f"plano_{i:03d}.mp4"
        frames = planned + (overlap if i < len(shots) - 1 else 0)
        query = script["scenes"][scene]["visual_query"]
        for _ in range(3):  # si un clip está corrupto se prueba con otro
            source, kind = library.get(query, i, scene)
            visuals.only_own(source, script["scenes"][scene].get("clips") or [])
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
    shutil.copytree(FONTS, workdir / "fonts", dirs_exist_ok=True)
    if overlap:
        sequence = workdir / "secuencia.mp4"
        sources = [arg for s in segments for arg in ("-i", s.name)]
        ffmpeg(*sources, "-filter_complex", crossfade_graph([f for _, f in shots], overlap, fps), "-map", "[seq]", "-an",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", 17, "-pix_fmt", "yuv420p", "-r", fps,
               "-video_track_timescale", 15360, sequence.name, cwd=workdir)
        joined = [sequence]
    else:
        joined = segments
    (workdir / "planos.txt").write_text("".join(f"file '{s.name}'\n" for s in joined), encoding="utf-8")

    # Rutas relativas con cwd=workdir: evita escapar ':' y '\' en los filtros de FFmpeg.
    inputs: list[Any] = ["-f", "concat", "-safe", 0, "-i", "planos.txt", "-i", narration.audio.resolve()]
    # La voz ya llega a su volumen final; normalizar la mezcla subiría la música en los silencios.
    finish = f"alimiter=limit=0.84:level=false,apad,atrim=0:{total:.3f}[a]"
    burn = "ass=subtitulos.ass:fontsdir=fonts" if cfg["subtitles"]["enabled"] else "null"
    # Las historias con muñecos acaban medio segundo en su portada: es el fotograma que TikTok e Instagram enseñan en el perfil.
    drawing = visuals.own_cover(script, workdir) if form == "short" and tail >= 1.6 else None
    held = 0.6 if drawing else 0
    fade = f"fade=t=out:st={max(total - 0.8 - held, 0):.3f}:d={0.5 if held else 0.8}" if tail >= 1 else "null"
    graph = f"[0:v]{GRADES[cfg['render']['grade']]},{burn},{fade}" + ("[base];[base][{n}:v]overlay=enable='gte(t,%.3f)',format=yuv420p[v];" % (total - held) if held else ",format=yuv420p[v];")
    if held:
        build_doll_cover(drawing, script["thumbnail_text"], FONTS / "Baloo2.ttf", output / "miniatura.jpg", vertical=True)
        script["cover_ms"] = round((total - held / 2) * 1000)
    music = get_music(cfg["music"], total, script.get("title", "") + script["scenes"][0]["narration"], workdir)
    if music:
        log.info("Música de fondo: %s", music.name)
        inputs += ["-stream_loop", -1, "-i", music.resolve()]
    if held:
        inputs += ["-loop", 1, "-t", f"{total:.3f}", "-i", (output / "miniatura.jpg").resolve()]
        graph = graph.replace("{n}", "3" if music else "2")
    if music:
        graph += (f"[1:a]aformat=channel_layouts=stereo,apad=pad_dur={tail + 1},loudnorm=I={cfg['render']['loudness_lufs']}:TP=-2:LRA=11,aresample=48000,asplit[voz][guia];"
                  f"[2:a]aformat=channel_layouts=stereo,loudnorm=I={cfg['music']['loudness_lufs']}:TP=-3:LRA=15,aresample=48000,"
                  f"atrim=0:{total:.3f},afade=t=in:d=0.5,afade=t=out:st={max(total - 1.5, 0):.3f}:d=1.5[m];"
                  f"[m][guia]sidechaincompress=threshold=0.04:ratio={cfg['music']['ducking']}:attack=60:release=700[baja];"
                  f"[voz][baja]amix=inputs=2:duration=first:normalize=0,{finish}")
    else:
        graph += f"[1:a]aformat=channel_layouts=stereo,loudnorm=I={cfg['render']['loudness_lufs']}:TP=-2:LRA=11,aresample=48000,{finish}"
    final = output / "video.mp4"
    ffmpeg(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
           "-preset", cfg["render"]["preset"], "-crf", cfg["render"]["crf"], "-profile:v", "high", "-r", fps,
           "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", final.resolve(), cwd=workdir)
    seconds = validate_video(final, size, total, limit)
    log.info("MP4 validado: %.1f s, %.1f MB", seconds, final.stat().st_size / 1e6)

    # Fotograma limpio, sin subtítulos, para la miniatura.
    frame = workdir / "fotograma.png"
    ffmpeg("-i", segments[min(1, len(segments) - 1)], "-frames:v", 1, frame)
    thumbnail = output / "miniatura.jpg" if held else build_thumbnail(frame, script["thumbnail_text"], FONTS / "Anton-Regular.ttf", output / "miniatura.jpg")
    srt = Path(shutil.copy(workdir / "subtitulos.srt", output / "subtitulos.srt"))
    credits = sorted(set(library.credits.values()))
    (output / "creditos.json").write_text(json.dumps(credits, ensure_ascii=False, indent=2), encoding="utf-8")
    return BuiltVideo(final, thumbnail, srt, seconds, credits, list(library.credits))
