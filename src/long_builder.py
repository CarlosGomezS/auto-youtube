"""Montaje de vídeos largos para dormir: narración lenta, planos a cámara lenta y música continua.

Cada plano se codifica una sola vez y después se unen sin recodificar: así 45 minutos caben en una ejecución gratuita.
"""
from __future__ import annotations

import logging
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import requests

from . import pieces, tts, visuals
from .config import video_size
from .long_script import add_chapters
from .media import MediaError, duration, ffmpeg, probe
from .music_maker import make_music
from .narrator import Narrator, NarratorUnavailable
from .subtitles import write_subtitles
from .thumbnail import build_doll_cover, build_night_thumbnail, build_story_thumbnail
from .tts import Word
from .video_builder import FONTS, GRADES, BuiltVideo, brightness, fit_shots, lift, plan_shots, render_shot, validate_video
from .visual_match import build_looker, choose_cover, hand_picked, match_scenes
from .visuals import download

log = logging.getLogger("largo")

FADE = 0.9
WORKERS = 4


def tell_stories(chapters: list[dict[str, Any]], narrator: Narrator, sleep: dict[str, Any],
                 workdir: Path) -> tuple[Path, list[float], list[float], list[Word]]:
    """Narrador expresivo: varias historias por petición (el cupo diario es corto) y silencio entre ellas."""
    pieces: list[Path] = []
    words: list[Word] = []
    starts, ends, clock, step = [], [], 0.0, sleep["stories_per_request"]
    for first in range(0, len(chapters), step):
        batch = chapters[first:first + step]
        texts = [p for c in batch for p in c["paragraphs"]]
        # En las colecciones, silencio tras el rótulo; en una historia única, los que marca el guion.
        pauses = [("long" if i == len(c["paragraphs"]) - 1 or (i == 0 and "pauses" not in c) else c.get("pauses", [""] * (i + 1))[i]) for c in batch for i in range(len(c["paragraphs"]))]
        take = narrator.tell(texts, pauses, workdir / f"toma_{first:02d}.wav")
        used, begin = 0, 0.0
        for n, chapter in enumerate(batch):
            size = len(chapter["paragraphs"])
            finish = take.ends[used + size - 1]
            piece = workdir / f"historia_{first + n:02d}.wav"
            ffmpeg("-i", take.audio, "-af", f"atrim={begin:.3f}:{finish:.3f},asetpts=PTS-STARTPTS,"
                   f"apad=pad_dur={sleep['chapter_pause']}", "-ar", 48000, "-ac", 1, piece)
            starts.append(clock)
            words += [Word(w, clock + s - begin, clock + e - begin) for w, s, e in take.words if begin <= s < finish]
            ends += [clock + e - begin for e in take.ends[used:used + size]]
            clock += duration(piece)
            ends[-1] = clock
            pieces.append(piece)
            used, begin = used + size, finish
        take.audio.unlink()
    listing, audio = workdir / "voz.txt", workdir / "voz.wav"
    listing.write_text("".join(f"file '{p.name}'\n" for p in pieces), encoding="utf-8")
    ffmpeg("-f", "concat", "-safe", 0, "-i", listing, "-c", "copy", audio)
    return audio, starts, ends, words


def narrate(chapters: list[dict[str, Any]], cfg: dict[str, Any], workdir: Path) -> tuple[Path, list[float], list[float], list[Word]]:
    """(audio, segundo en que empieza cada capítulo, segundo en que termina cada párrafo, palabras para los subtítulos). Sintetiza varios párrafos a la vez."""
    opts, sleep = cfg["voice"], cfg["sleep"]
    if opts["provider"] == "narrador" and sleep.get("collection"):
        try:
            return tell_stories(chapters, Narrator(opts["narrator"]), sleep, workdir)
        except NarratorUnavailable as exc:
            if not opts["narrator"]["backup_voice"]:
                raise
            log.warning("%s: se usa la voz de reserva en todo el vídeo", exc)
    provider = tts.PROVIDERS[opts["provider"]](opts)
    jobs = [(c, p, text, p == len(chapter["paragraphs"]) - 1)
            for c, chapter in enumerate(chapters) for p, text in enumerate(chapter["paragraphs"])]

    def speak(job: tuple[int, int, str, bool]) -> tuple[Path, float]:
        c, p, text, is_last = job
        raw, clean = workdir / f"v_{c:02d}_{p:03d}.mp3", workdir / f"v_{c:02d}_{p:03d}.wav"
        words = provider.synthesize(text, raw)
        if not raw.exists() or raw.stat().st_size < 500:
            raise MediaError(f"Voz vacía en el capítulo {c + 1}, párrafo {p + 1}")
        length = duration(raw)
        if words:
            length = min(length, words[-1].end + 0.25)
        pause = sleep["chapter_pause"] if is_last else sleep["paragraph_pause"]
        ffmpeg("-i", raw, "-af", f"atrim=0:{length:.3f},apad=pad_dur={pause}", "-ar", 48000, "-ac", 1, clean)
        raw.unlink()
        return clean, duration(clean)

    with ThreadPoolExecutor(WORKERS) as pool:
        spoken = list(pool.map(speak, jobs))
    starts, ends, clock = [], [], 0.0
    for (c, p, _, _), (_, seconds) in zip(jobs, spoken):
        if p == 0:
            starts.append(clock)
        clock += seconds
        ends.append(clock)
    listing, audio = workdir / "voz.txt", workdir / "voz.wav"
    listing.write_text("".join(f"file '{path.name}'\n" for path, _ in spoken), encoding="utf-8")
    ffmpeg("-f", "concat", "-safe", 0, "-i", listing, "-af", opts.get("tone_filter") or "anull", audio)
    for path, _ in spoken:
        path.unlink()
    return audio, starts, ends, []


def render_clip(source: Path, kind: str, target: Path, cfg: dict[str, Any]) -> float:
    """Plano a cámara lenta, oscurecido y con fundidos a negro. Devuelve su duración."""
    (w, h), fps, sleep = video_size(cfg), cfg["render"]["fps"], cfg["sleep"]
    fit = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    if kind == "image":
        seconds, frames = float(sleep["shot_seconds"]), round(sleep["shot_seconds"] * fps)
        move = (f"scale={w * 3 // 2}:{h * 3 // 2}:force_original_aspect_ratio=increase,crop={w * 3 // 2}:{h * 3 // 2},"
                f"zoompan=z='1+0.10*on/{frames}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={frames}:s={w}x{h}:fps={fps},setsar=1")
    else:
        available = float(probe(source)["format"].get("duration", 0)) - 0.2
        if available < 5:
            raise MediaError("clip demasiado corto")
        seconds = round(min(sleep["shot_seconds"], available * sleep["slow_motion"]) * fps) / fps
        # 'framerate' mezcla fotogramas vecinos: la cámara lenta queda fluida y no a saltos.
        move = f"{fit},setpts={sleep['slow_motion']}*(PTS-STARTPTS),framerate=fps={fps}"
    ffmpeg("-i", source, "-vf", f"{move},{GRADES[cfg['render']['grade']]},fade=t=in:d={FADE},"
           f"fade=t=out:st={seconds - FADE:.3f}:d={FADE},format=yuv420p", "-frames:v", round(seconds * fps), "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", 23, "-r", fps, "-g", fps * 2, "-video_track_timescale", 12288,
           "-threads", 2, target)
    real = duration(target)
    if real < 4:
        raise MediaError("plano demasiado corto")
    return real


def sequence(chapter_ends: list[float], clips: list[list[tuple[str, float]]], total: float) -> list[str]:
    """Orden de los planos: cada capítulo recorre los suyos y vuelve a empezar hasta llenar su tiempo."""
    order: list[str] = []
    clock = 0.0
    for c, end in enumerate(chapter_ends):
        end = total if c == len(chapter_ends) - 1 else end
        own, i = clips[c], 0
        while clock < end - (2 if c < len(chapter_ends) - 1 else 0):
            name, seconds = own[i % len(own)]
            if len(own) > 1 and order and order[-1] == name:
                i += 1
                continue
            order.append(name)
            clock += seconds
            i += 1
    return order


def prepare_clips(chapters: list[dict[str, Any]], cover_query: str, cfg: dict[str, Any],
                  workdir: Path) -> tuple[list[list[tuple[str, float]]], visuals.VisualLibrary, Path]:
    library = visuals.VisualLibrary(cfg["visuals"], video_size(cfg), workdir)
    cover = workdir / "portada.png"
    jobs = [(c, q) for c, chapter in enumerate(chapters) for q in chapter["visual_queries"][:cfg["sleep"]["shots_per_chapter"]]]

    def work(index: int, source: Path, kind: str) -> float | None:
        target = workdir / f"p_{index:03d}.mp4"
        try:
            return render_clip(source, kind, target, cfg)
        except MediaError as exc:
            log.warning("Plano %d descartado: %s", index, str(exc)[-120:].strip())
            return None
        finally:
            source.unlink(missing_ok=True)

    clips: list[list[tuple[str, float]]] = [[] for _ in chapters]
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = []
        source, kind = library.get(cover_query, 999)
        try:
            ffmpeg(*(["-ss", 1.5] if kind == "video" else []), "-i", source, "-frames:v", 1, cover)
        except MediaError:
            cover.unlink(missing_ok=True)  # se usará un fotograma del vídeo
        source.unlink(missing_ok=True)
        for index, (c, query) in enumerate(jobs):
            while sum(not f.done() for _, _, f in futures) >= WORKERS + 2:  # no llenar el disco de clips en espera
                next(f for _, _, f in futures if not f.done()).result()
            source, kind = library.get(query, index)
            futures.append((c, index, pool.submit(work, index, source, kind)))
        for c, index, future in futures:
            seconds = future.result()
            if seconds:
                clips[c].append((f"p_{index:03d}.mp4", seconds))
    done = sum(map(len, clips))
    if done < len(jobs) * 0.5 or (cfg["visuals"]["provider"] != "offline" and library.generated > len(jobs) * 0.4):
        raise MediaError(f"Solo hay {done - library.generated} planos buenos de {len(jobs)}")
    for c, own in enumerate(clips):  # un capítulo sin planos toma los del vecino
        if not own:
            clips[c] = next(other for other in clips if other)
    log.info("%d planos distintos listos", done)
    return clips, library, cover


def join_own(shots: list[tuple[int, int]], names: list[list[str]]) -> list[tuple[int, int]]:
    """Una escena animada que cubre varias frases seguidas es un solo plano: si no, volvería a empezar en cada frase."""
    joined: list[tuple[int, int]] = []
    for scene, frames in shots:
        own = names[scene] if scene < len(names) else []
        if joined and own and own[0].startswith("d:") and names[joined[-1][0]] == own:
            joined[-1] = (joined[-1][0], joined[-1][1] + frames)
        else:
            joined.append((scene, frames))
    return joined


def story_clips(chapters: list[dict[str, Any]], ends: list[float], total: float, cfg: dict[str, Any],
                cover_query: str, workdir: Path, words: list[Word], about: str = "", phrase: str = "") -> tuple[list[str], visuals.VisualLibrary, Path]:
    """Un plano para cada frase, justo lo que dura la frase. Devuelve los planos en orden."""
    library, size, fps = visuals.VisualLibrary(cfg["visuals"], video_size(cfg), workdir), video_size(cfg), cfg["render"]["fps"]
    scenes = [s for c in chapters for s in zip(c["paragraphs"], c["visual_queries"])]
    # La portada también se revisa, como una escena más.
    names = [n for c in chapters for n in c.get("clips", [])]
    if len(names) == len(scenes) and cfg["visuals"]["provider"] == "pixabay":
        hand_picked(library, names)
    else:
        match_scenes(build_looker(cfg), library, [*scenes, (chapters[0]["title"], cover_query)], cfg["visuals"]["match"], about)
    cover = workdir / "portada.png"
    animated = bool(names) and all(n and n[0].startswith("d:") for n in names)  # la portada es un dibujo suyo: no se busca foto
    picked = None if animated else choose_cover(build_looker(cfg), library, [cover_query, " ".join(cover_query.split()[:2])], phrase, about) if about else None
    if picked:
        try:
            download(picked[0].url, cover)
            library.used.add(picked[0].uid)
            library.credits[picked[0].uid] = f"{picked[0].author} ({picked[0].page})"
            library.cover_subject = picked[1]
        except (requests.RequestException, MediaError) as exc:
            log.warning("Foto de portada sin descargar: %s", exc)
            picked = None
    if not picked and not animated:
        source, kind = library.get(cover_query, 9999, len(scenes))
        try:
            ffmpeg(*(["-ss", 1.5] if kind == "video" else []), "-i", source, "-frames:v", 1, cover)
        except MediaError:
            cover.unlink(missing_ok=True)
        source.unlink(missing_ok=True)
    shots = join_own(fit_shots(plan_shots(ends, total, cfg["sleep"]["shot_seconds"], fps), library.chosen, round(9 * fps)), names)
    order = [f"p_{i:03d}.mp4" for i in range(len(shots))]
    subtitles = ""
    if words and cfg["subtitles"]["enabled"]:
        shutil.copytree(FONTS, workdir / "fonts", dirs_exist_ok=True)
        subtitles = f"ass={write_subtitles(words, cfg, size, workdir)[0]}:fontsdir={workdir / 'fonts'}"
    begins = [sum(frames for _, frames in shots[:i]) / fps for i in range(len(shots))]

    def look(i: int) -> str:
        """Fundido a negro al cambiar de historia, para que se note dónde acaba una y empieza otra."""
        first = scenes[shots[i][0]] in openings and (i == 0 or shots[i - 1][0] != shots[i][0])
        parts = [GRADES[cfg["render"]["grade"]]] + ([f"fade=t=in:d={FADE}"] if first else [])
        if subtitles:  # cada plano lleva ya su trozo de subtítulos: no hay que codificar el vídeo dos veces
            parts += [f"setpts=PTS+{begins[i]:.4f}/TB", subtitles, "setpts=PTS-STARTPTS"]
        return ",".join(parts)

    openings = [(c["paragraphs"][0], c["visual_queries"][0]) for c in chapters]

    def work(i: int, source: Path, kind: str) -> None:
        try:
            light = lift(brightness(source, kind, workdir, str(i))) if cfg["render"].get("lift") else "null"
            render_shot(source, kind, shots[i][1], size, fps, workdir / order[i], i, f"{light},{look(i)}")
        except MediaError as exc:
            log.warning("Plano %d defectuoso: %s", i, str(exc)[-120:].strip())
            library.generated += 1
            plain = visuals.make_background(workdir / f"fondo_{i:03d}.png", size, str(i))
            render_shot(plain, "image", shots[i][1], size, fps, workdir / order[i], i, look(i))
        finally:
            source.unlink(missing_ok=True)

    with ThreadPoolExecutor(WORKERS) as pool:
        futures = []
        for i, (scene, _) in enumerate(shots):
            while sum(not f.done() for f in futures) >= WORKERS + 2:  # no llenar el disco de clips en espera
                next(f for f in futures if not f.done()).result()
            source, kind = library.get(scenes[scene][1], i, scene)
            visuals.only_own(source, names[scene] if scene < len(names) else [])
            futures.append(pool.submit(work, i, source, kind))
        for future in futures:
            future.result()
    if cfg["visuals"]["provider"] != "offline" and library.generated > len(shots) * 0.2:
        raise MediaError(f"{library.generated} de {len(shots)} planos sin clip real: calidad insuficiente")
    log.info("%d planos listos, uno por frase", len(shots))
    return order, library, cover


def sleep_music(seed: str, cfg: dict[str, Any], workdir: Path) -> Path:
    """Varias piezas distintas encadenadas con fundidos largos; después se repite el conjunto."""
    count = cfg["sleep"]["music_pieces"]
    calm = cfg["sleep"]["calm_music"]
    pieces = [make_music(240 if calm else 90, f"{seed}-{i}", workdir, name=f"nana_{i}", sleep=calm,
                         palette=cfg["music"].get("palette", "piano y cuerdas")) for i in range(count)]
    if count == 1:
        return pieces[0]
    graph, label = [], "[0:a]"
    for i in range(1, count):
        out = "[a]" if i == count - 1 else f"[m{i}]"
        graph.append(f"{label}[{i}:a]acrossfade=d=10:c1=tri:c2=tri{out}")
        label = out
    target = workdir / "nana.wav"
    ffmpeg(*[a for p in pieces for a in ("-i", p)], "-filter_complex", ";".join(graph), "-map", "[a]", target)
    for piece in pieces:
        piece.unlink()
    return target


def build_long_video(script: dict[str, Any], cfg: dict[str, Any], output: Path, workdir: Path) -> BuiltVideo:
    output.mkdir(parents=True, exist_ok=True)
    chapters, sleep = script["chapters"], cfg["sleep"]
    voice, starts, ends, words = narrate(chapters, cfg, workdir)
    spoken = ends[-1]
    total = round(spoken + sleep["tail_seconds"], 1)
    log.info("Narración lista: %.1f min", spoken / 60)
    if spoken < sleep["min_minutes"] * 60 and cfg["voice"]["provider"] != "offline":
        raise MediaError(f"La narración solo dura {spoken / 60:.1f} minutos")

    if sleep.get("collection"):
        order, library, cover = story_clips(chapters, ends, total, cfg, script["thumbnail_query"], workdir, words, script.get("world", ""), script["thumbnail_text"])
    else:
        clips, library, cover = prepare_clips(chapters, script["thumbnail_query"], cfg, workdir)
        order = sequence([*starts[1:], total], clips, total + 1)
    (workdir / "planos.txt").write_text("".join(f"file '{name}'\n" for name in order), encoding="utf-8")

    music = sleep_music(script["title"], cfg, workdir)
    log.info("Mezcla final: %.1f min, %d planos", total / 60, len(order))
    fade = min(40, sleep["tail_seconds"] * 0.6)
    graph = (f"[1:a]aformat=channel_layouts=stereo,loudnorm=I={cfg['render']['loudness_lufs']}:TP=-2:LRA=9,aresample=48000,"
             f"apad=whole_dur={total},asplit[voz][guia];"
             f"[2:a]aformat=channel_layouts=stereo,loudnorm=I={cfg['music']['loudness_lufs']}:TP=-6:LRA=9,aresample=48000,"
             f"atrim=0:{total},afade=t=in:d=2[m];"
             "[m][guia]sidechaincompress=threshold=0.04:ratio=2:attack=200:release=1800[baja];"
             f"anoisesrc=color=brown:sample_rate=48000:duration={total},lowpass=f=900,volume={sleep['noise_db']}dB,"
             "aformat=channel_layouts=stereo[ruido];"
             "[voz][baja][ruido]amix=inputs=3:duration=first:normalize=0,"
             f"alimiter=limit=0.84:level=false,atrim=0:{total},"
             f"afade=t=out:st={total - fade}:d={fade}[a]")
    final = output / "video.mp4"
    ffmpeg("-f", "concat", "-safe", 0, "-i", "planos.txt", "-i", voice.name, "-stream_loop", -1, "-i", music.name,
           "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
           "-t", total, "-movflags", "+faststart", final.resolve(), cwd=workdir)
    seconds = validate_video(final, video_size(cfg), total, tolerance=3)
    log.info("MP4 validado: %.1f min, %.0f MB", seconds / 60, final.stat().st_size / 1e6)

    if sleep.get("collection") and words and not sleep.get("novel"):
        try:  # para sacar luego cada historia en vertical; si falla, el largo sale igual
            pieces.cut_material(chapters, voice, ends, words, sleep["chapter_pause"], output / "trozos.zip")
        except Exception as exc:  # noqa: BLE001
            log.warning("No se ha guardado el material para los trozos: %s", str(exc)[-200:])
    script["description"] = add_chapters(script["description"], [c["title"] for c in chapters], starts, script["footer"])
    log.info("Descripción: %s", script["description"].replace("\n", " / "))
    if not cover.exists():
        ffmpeg("-ss", 3, "-i", workdir / order[0], "-frames:v", 1, cover)
    drawing = visuals.own_cover(script, workdir)
    if drawing:
        thumbnail = build_doll_cover(drawing, script["thumbnail_text"], FONTS / "Baloo2.ttf", output / "miniatura.jpg")
        return BuiltVideo(final, thumbnail, final, seconds, sorted(set(library.credits.values())), list(library.credits))
    if sleep.get("novel"):
        thumbnail = build_story_thumbnail(cover, script["thumbnail_text"], FONTS / "CrimsonText-SemiBold.ttf", output / "miniatura.jpg", sleep["label"],
                                          getattr(library, "cover_subject", None))
        return BuiltVideo(final, thumbnail, final, seconds, sorted(set(library.credits.values())), list(library.credits))
    thumbnail = build_night_thumbnail(cover, script["thumbnail_text"], FONTS / "CrimsonText-SemiBold.ttf", output / "miniatura.jpg",
                                      label=sleep["label"])
    return BuiltVideo(final, thumbnail, final, seconds, sorted(set(library.credits.values())),
                      list(library.credits))
