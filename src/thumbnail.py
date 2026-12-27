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


def build_night_thumbnail(frame: Path, text: str, font_path: Path, target: Path, label: str = "Historia para dormir") -> Path:
    """Portada nocturna: imagen en penumbra, luna creciente y título grande en crema."""
    width, height = SIZE
    with Image.open(frame) as source:
        image = ImageOps.fit(source.convert("RGB"), SIZE)
    image = ImageEnhance.Brightness(ImageEnhance.Color(image).enhance(0.85)).enhance(0.8)
    # Velo azul noche: denso a la izquierda, donde va el texto, y transparente a la derecha.
    veil = Image.new("L", (width, 1))
    veil.putdata([int(235 * max(0.12, 1 - x / (width * 0.85))) for x in range(width)])
    image = Image.composite(Image.new("RGB", SIZE, "#0B1033"), image, veil.resize(SIZE))

    scale = 4  # la luna se dibuja en grande y se reduce para que el borde sea limpio
    moon = Image.new("L", (190 * scale, 190 * scale), 0)
    pen = ImageDraw.Draw(moon)
    pen.ellipse((0, 0, 189 * scale, 189 * scale), fill=255)
    pen.ellipse((62 * scale, -18 * scale, 226 * scale, 146 * scale), fill=0)
    moon = moon.resize((190, 190), Image.LANCZOS)
    if label:  # la luna es la seña de las historias para dormir
        image.paste(Image.new("RGB", moon.size, "#FFE2A8"), (width - 260, 60), moon)

    draw, words = ImageDraw.Draw(image), text.split()
    size = 170
    while True:
        font = ImageFont.truetype(str(font_path), size)
        lines, current = [], ""
        for word in words:
            attempt = f"{current} {word}".strip()
            if current and draw.textlength(attempt, font=font) > width * 0.68:
                lines.append(current)
                current = word
            else:
                current = attempt
        lines.append(current)
        if size <= 80 or (len(lines) <= 3 and max(draw.textlength(line, font=font) for line in lines) <= width * 0.72):
            break
        size -= 6
    step = int(size * 0.98)
    y = (height - step * len(lines) - 80) // 2
    for line in lines:
        draw.text((74, y + 5), line, font=font, fill="#060818")
        draw.text((70, y), line, font=font, fill="#FFF1D6")
        y += step
    if label:
        draw.text((74, y + 34), label, font=ImageFont.truetype(str(font_path), 62), fill="#FFD48A")
    for quality in (92, 82, 70):
        image.save(target, "JPEG", quality=quality)
        if target.stat().st_size < 2_000_000:
            break
    return target
