"""Compositor: crea una pieza original de piano, cuerdas y chelo para cada vídeo. Sin derechos de terceros."""
from __future__ import annotations

import logging
import random
from pathlib import Path

import mido

from .media import MediaError, ffmpeg, run

log = logging.getLogger("musica")

SOUNDFONTS = ("/usr/share/sounds/sf2/FluidR3_GM.sf2", "/usr/share/sounds/sf2/default-GM.sf2")
TICKS = 480
# Grados de la escala mayor (0 = tónica). Progresiones que suenan nostálgicas y acaban en calma.
PROGRESSIONS = [[5, 3, 0, 4], [0, 4, 5, 3], [3, 4, 2, 5], [0, 2, 3, 3], [5, 2, 3, 0], [0, 5, 3, 4]]
SCALE = [0, 2, 4, 5, 7, 9, 11]
ARPEGGIOS = [[0, 2, 4, 7, 4, 2, 4, 2], [0, 4, 7, 9, 7, 4, 7, 4], [0, 4, 2, 4, 7, 4, 2, 4]]
MOTIFS = [[(0, 2), (1, 1), (2, 1)], [(2, 1), (1, 1), (0, 2)], [(0, 1), (2, 1), (1, 2)], [(4, 1.5), (2, .5), (1, 2)], [(2, 3), (1, 1)]]
PIANO, STRINGS, CELLO = 0, 1, 2
# (melodía, colchón, grave) en instrumentos General MIDI. Mismo carácter, distinto color en cada vídeo.
PALETTES = {
    "piano y cuerdas": (0, 48, 42),
    "guitarra y cuerdas": (24, 49, 42),
    "caja de música": (10, 50, 43),
    "piano y coro": (0, 52, 42),
    "arpa y chelo": (46, 48, 42),
    "piano y chelo": (0, 50, 42),
    "celesta y cuerdas": (8, 49, 42),
    "guitarra y coro": (24, 52, 42),
}
# Paletas con carácter propio, solo para los tipos que las piden en config.yaml.
SPECIAL = {
    "épica": (60, 48, 43),        # trompa, cuerdas y contrabajo
    "misterio": (8, 44, 43),      # celesta, trémolo y contrabajo
    "curiosa": (11, 45, 32),      # vibráfono, pizzicato y bajo
}
MOODS = {  # (pulsaciones mínimas y máximas, progresiones)
    "épica": ((88, 98), [[5, 3, 0, 4], [5, 5, 3, 4]]),
    "misterio": ((54, 62), [[5, 1, 5, 2], [5, 3, 1, 2]]),
    "curiosa": ((96, 108), [[0, 5, 3, 4], [0, 2, 3, 4]]),
}


def _pitch(degree: int, root: int) -> int:
    return root + 12 * (degree // 7) + SCALE[degree % 7]


def compose(seconds: float, seed: str, palette: str = "piano y cuerdas") -> mido.MidiFile:
    rng = random.Random(seed)
    root = rng.choice([48, 50, 51, 53, 55, 56])  # Do, Re, Mib, Fa, Sol, Lab
    tempo, chords = MOODS.get(palette, ((62, 74), PROGRESSIONS))
    bpm = rng.uniform(*tempo)
    progression, arpeggio = rng.choice(chords), rng.choice(ARPEGGIOS)
    motif_a, motif_b = rng.sample(MOTIFS, 2)
    beat = 60 / bpm
    bars = max(4, int(seconds / (beat * 4)))
    beat = seconds / (bars * 4)  # la pieza acaba justo con el vídeo
    notes: list[tuple[float, float, int, int, int]] = []  # inicio, duración, canal, nota, fuerza

    def play(start: float, length: float, channel: int, pitch: int, velocity: float) -> None:
        if channel == PIANO:
            start += rng.uniform(0, .018)
            velocity += rng.uniform(-5, 5)
        notes.append((max(start, 0), length, channel, pitch, int(max(18, min(112, velocity)))))

    previous = 9
    for bar in range(bars - 1):
        t0, chord = bar * 4 * beat, progression[bar % 4]
        rise = bar / max(bars - 2, 1)          # la intensidad crece hasta el final
        swell = 1 if bar >= bars * .3 else 0   # las cuerdas entran cuando la historia ya ha arrancado
        for i, step in enumerate(arpeggio):    # mano izquierda
            play(t0 + i * beat / 2, beat * 1.6, PIANO, _pitch(chord + step, root - 12 if i == 0 else root), 40 + 14 * rise)
        clock = t0 + (beat if bar == 0 else 0)  # melodía: un motivo que se repite y responde
        for offset, length in (motif_a if bar % 4 in (0, 1) else motif_b if bar % 4 == 2 else [(0, 4)]):
            if clock >= t0 + 4 * beat - .01:
                break
            tones = [chord + k + offset for k in (7, 9, 11, 14)]
            degree = min(tones, key=lambda d: (abs(d - previous), rng.random()))
            length = min(length * beat, t0 + 4 * beat - clock)
            play(clock, length * 1.05, PIANO, _pitch(degree, root + 12), 62 + 20 * rise)
            previous, clock = degree, clock + length
        if swell:
            for step in (0, 2, 4):
                play(t0, beat * 4.1, STRINGS, _pitch(chord + step, root), 34 + 34 * rise)
        if bar >= bars * .55:
            play(t0, beat * 2.05, CELLO, _pitch(chord + 4, root), 52 + 26 * rise)
            play(t0 + 2 * beat, beat * 2.05, CELLO, _pitch(chord + (2 if bar % 2 else 3), root), 50 + 26 * rise)
    end = (bars - 1) * 4 * beat  # acorde final, arpegiado y dejado sonar
    for i, step in enumerate((-7, 0, 4, 7, 9, 14)):
        play(end + i * .11, beat * 4, PIANO, _pitch(step, root), 78 - 3 * i)
    for step in (0, 2, 4):
        play(end, beat * 3.6, STRINGS, _pitch(step, root), 66)

    return _to_midi(notes, {**PALETTES, **SPECIAL}[palette])


def compose_sleep(seconds: float, seed: str) -> mido.MidiFile:
    """Música para dormir: muy lenta, sin crescendos ni golpes, con notas sueltas de piano sobre un colchón de cuerdas."""
    rng = random.Random(seed)
    root, beat = rng.choice([48, 50, 51, 53]), 60 / rng.uniform(44, 50)
    progression = rng.choice([[0, 3, 5, 4], [0, 5, 3, 0], [3, 0, 5, 4], [5, 3, 0, 0]])
    notes: list[tuple[float, float, int, int, int]] = []
    bar, clock, previous = 0, 0.0, 9
    while clock < seconds - 8 * beat:
        chord = progression[bar % 4]
        for step in (0, 4, 9):  # acorde abierto y largo, solapado con el siguiente
            notes.append((clock, beat * 8.6, STRINGS, _pitch(chord + step, root), rng.randint(26, 32)))
        for i, step in enumerate((-7, 4, 0, 7)):
            notes.append((clock + i * 2 * beat + rng.uniform(0, .05), beat * 3, PIANO, _pitch(chord + step, root), rng.randint(26, 34)))
        for offset in rng.sample([1, 3, 5, 7], rng.choice([1, 2, 2])):  # melodía escasa, con silencios
            degree = min((chord + k for k in (7, 9, 11, 14)), key=lambda d: (abs(d - previous), rng.random()))
            notes.append((clock + offset * beat + rng.uniform(0, .06), beat * 3.5, PIANO, _pitch(degree, root + 12), rng.randint(30, 42)))
            previous = degree + rng.choice([-1, 0, 1, 2])
            previous = max(6, min(14, previous))
        clock += 8 * beat
        bar += 1
    return _to_midi(notes)


def _to_midi(notes: list[tuple[float, float, int, int, int]],
             programs: tuple[int, int, int] = PALETTES["piano y cuerdas"]) -> mido.MidiFile:
    midi = mido.MidiFile(ticks_per_beat=TICKS)
    track = mido.MidiTrack()
    midi.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=500_000))  # 1 s = 2 * TICKS
    for channel, program, volume, pan, reverb in (
            (PIANO, programs[0], 112, 60, 80), (STRINGS, programs[1], 74, 74, 100), (CELLO, programs[2], 78, 48, 95)):
        track.append(mido.Message("program_change", channel=channel, program=program))
        for control, value in ((7, volume), (10, pan), (91, reverb)):
            track.append(mido.Message("control_change", channel=channel, control=control, value=value))
    events = []
    for start, length, channel, pitch, velocity in notes:
        events.append((start, 1, mido.Message("note_on", channel=channel, note=pitch, velocity=velocity)))
        events.append((start + length, 0, mido.Message("note_off", channel=channel, note=pitch)))
    clock = 0
    for when, _, message in sorted(events, key=lambda e: (e[0], e[1])):
        tick = round(when * 2 * TICKS)
        track.append(message.copy(time=tick - clock))
        clock = tick
    return midi


def make_music(seconds: float, seed: str, workdir: Path, name: str = "musica", sleep: bool = False,
               palette: str = "piano y cuerdas") -> Path:
    soundfont = next((s for s in SOUNDFONTS if Path(s).exists()), None)
    if not soundfont:
        raise MediaError("Falta el banco de sonidos: instala fluidsynth y fluid-soundfont-gm")
    score, raw, final = workdir / f"{name}.mid", workdir / f"{name}_cruda.wav", workdir / f"{name}.wav"
    (compose_sleep(seconds, seed) if sleep else compose(seconds, seed, palette)).save(score)
    run(["fluidsynth", "-ni", "-g", "0.6", "-r", "48000", "-o", "synth.reverb.room-size=0.75", "-o", "synth.reverb.level=0.6",
         "-F", str(raw), soundfont, str(score)], timeout=300)
    # Quita aspereza digital y retumbe para que quede cálido y deje sitio a la voz.
    ffmpeg("-i", raw, "-af", f"highpass=f=45,lowpass=f={4500 if sleep else 9000},equalizer=f=2600:t=q:w=1.1:g=-3,atrim=0:{seconds:.3f}",
           "-ar", 48000, "-ac", 2, final)
    raw.unlink()
    log.info("Música original compuesta: %.1f s", seconds)
    return final
