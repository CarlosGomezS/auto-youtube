"""Subtítulos sincronizados: ASS dinámico para quemar y SRT de acompañamiento."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .tts import Word


ANIMATIONS = {"pop": "{\\fscx85\\fscy85\\t(0,90,\\fscx100\\fscy100)}", "fade": "{\\fad(160,0)}"}


def group_words(words: list[Word], max_words: int, max_chars: int) -> list[list[Word]]:
    """Agrupa sin pasar de los límites y corta en los signos de puntuación y en las pausas."""
    groups: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        if current:
            length = sum(len(w.text) + 1 for w in current) + len(word.text)
            if (len(current) >= max_words or length > max_chars or word.start - current[-1].end > 0.6
                    or current[-1].text[-1] in ".,;:?!…"):
                groups.append(current)
                current = []
        current.append(word)
    return groups + ([current] if current else [])


def _timestamp(seconds: float, separator: str) -> str:
    """ASS usa centésimas (0:00:01.50) y SRT milésimas (00:00:01,500)."""
    unit = 100 if separator == "." else 1000
    total = max(0, round(seconds * unit))
    s, frac = divmod(total, unit)
    clock = f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"
    return f"{clock[1:]}.{frac:02d}" if unit == 100 else f"{clock},{frac:03d}"


def _color(rgb: str) -> str:
    rgb = rgb.lstrip("#")
    return f"&H00{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}".upper()  # ASS usa BGR


def _clean(text: str) -> str:
    return re.sub(r"[{}\\\n]", "", text)


def write_subtitles(words: list[Word], cfg: dict[str, Any], size: tuple[int, int], workdir: Path) -> tuple[Path, Path]:
    opts = cfg["subtitles"]
    style = opts[cfg["content"]["format"]]
    highlight, base = _color(opts["highlight_color"]), _color(opts["color"])
    side = 170 if size[1] > size[0] else 80  # en vertical, los botones de YouTube, TikTok e Instagram tapan el lado derecho
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {size[0]}
PlayResY: {size[1]}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Base,{opts['font']},{style['size']},{base},{base},&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,{style['outline']},2,2,{side},{side},{style['margin_bottom']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    groups = group_words(words, style["max_words"], style["max_chars"])
    ass, srt = [], []
    for g, group in enumerate(groups):
        # El texto aguanta hasta el siguiente grupo, salvo en las pausas largas.
        following = groups[g + 1][0].start if g + 1 < len(groups) else group[-1].end + 0.3
        group_end = min(following, group[-1].end + 0.4)
        texts = [_clean(w.text) for w in group]
        shown = [t.upper() for t in texts] if opts["uppercase"] else texts
        for i, word in enumerate(group):
            end = group[i + 1].start if i + 1 < len(group) else group_end
            if end - word.start < 0.01:
                continue
            line = " ".join(f"{{\\c{highlight}&}}{t}{{\\c{base}&}}" if i == j else t for j, t in enumerate(shown))
            pop = ANIMATIONS[opts["animation"]] if i == 0 else ""
            ass.append(f"Dialogue: 0,{_timestamp(word.start, '.')},{_timestamp(end, '.')},Base,,0,0,0,,{pop}{line}")
        srt.append(f"{g + 1}\n{_timestamp(group[0].start, ',')} --> {_timestamp(group_end, ',')}\n{' '.join(texts)}\n")
    ass_path, srt_path = workdir / "subtitulos.ass", workdir / "subtitulos.srt"
    ass_path.write_text(header + "\n".join(ass) + "\n", encoding="utf-8")
    srt_path.write_text("\n".join(srt), encoding="utf-8")
    return ass_path, srt_path
