"""Miniatura 1280x720 con un fotograma del vídeo y un texto corto."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

SIZE = (1280, 720)


def build_thumbnail(frame: Path, text: str, font_path: Path, target: Path) -> Path:
    with Image.open(frame) as source:
        image = ImageOps.fit(source.convert("RGB"), SIZE)
    image = ImageEnhance.Brightness(ImageEnhance.Color(image).enhance(1.25)).enhance(0.7)
    draw = ImageDraw.Draw(image)
    words = text.upper().split()
    half = (len(words) + 1) // 2
    lines = [" ".join(words)] if len(words) < 3 else [" ".join(words[:half]), " ".join(words[half:])]
    size = 230
    while size > 60:
        font = ImageFont.truetype(str(font_path), size)
        if max(draw.textlength(line, font=font) for line in lines) <= SIZE[0] - 120:
            break
        size -= 6
    y = SIZE[1] - 50 - int(size * 1.2) * len(lines)
    for i, line in enumerate(lines):
        draw.text((60, y + i * int(size * 1.2)), line, font=font, fill="#FFE100" if i == len(lines) - 1 else "white",
                  stroke_width=max(6, size // 18), stroke_fill="black")
    for quality in (92, 82, 70):  # YouTube admite 2 MB
        image.save(target, "JPEG", quality=quality)
        if target.stat().st_size < 2_000_000:
            break
    return target
