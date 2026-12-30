"""Miniatura 1280x720 con un fotograma del vídeo y un texto corto."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageStat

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


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font_path: Path, width: int, rows: int, largest: int, smallest: int) -> tuple[list[str], ImageFont.FreeTypeFont]:
    size = largest
    while True:
        font, lines, current = ImageFont.truetype(str(font_path), size), [], ""
        for word in text.split():
            attempt = f"{current} {word}".strip()
            if current and draw.textlength(attempt, font=font) > width:
                lines.append(current)
                current = word
            else:
                current = attempt
        lines.append(current)
        if size <= smallest or (len(lines) <= rows and max(draw.textlength(line, font=font) for line in lines) <= width):
            return lines, font
        size -= 4


def build_story_thumbnail(photo: Path, text: str, font_path: Path, target: Path, label: str, subject: float | None = None,
                          channel: str = "Un Minuto para Sentir", scene: tuple[float, float] | None = None) -> Path:
    """`scene`: la foto enseña a dos personas entre esas posiciones (0 izquierda, 1 derecha); se ven las dos y la frase va más estrecha.

    La portada de siempre: a la derecha, la persona con luz cálida; a la izquierda, la frase; abajo, la ventana encendida del canal."""
    width, height = SIZE
    with Image.open(photo) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    room = 0
    if scene:
        start, end = (int(v * image.width) for v in scene)
        image = image.crop((start, 0, end, image.height))
        image = image.resize((round(image.width * height / image.height), height), Image.LANCZOS)
        room = max(0, width - image.width)  # lo que queda libre a la izquierda es para la frase
        edge = image.crop((0, 0, 4, height)).resize((max(1, room), height)).filter(ImageFilter.GaussianBlur(20))
        canvas = Image.new("RGB", SIZE)
        canvas.paste(edge, (0, 0))
        canvas.paste(image, (width - image.width, 0))
        image = canvas
    elif subject is not None:  # se sabe dónde está la persona (0 izquierda, 1 derecha): se encuadra para que caiga a la derecha
        if subject < .5:
            image, subject = ImageOps.mirror(image), 1 - subject
        full = min(image.width, image.height * width / height)
        crop = full * .86
        x = min(max(subject * image.width - .73 * crop, 0), image.width - crop)
        y = (image.height - crop * height / width) * .3
        image = image.crop((int(x), int(y), int(x + crop), int(y + crop * height / width)))
    image = image if scene else ImageOps.fit(image, SIZE, Image.LANCZOS, centering=(.5, .35))
    edges = image.convert("L").resize((320, 180)).filter(ImageFilter.FIND_EDGES).crop((4, 4, 316, 176))
    left, right = (ImageStat.Stat(edges.crop(box)).mean[0] for box in ((0, 0, 140, 172), (172, 0, 312, 172)))
    if not scene and subject is None and left > right * 1.15:  # la persona estaba a la izquierda: se le da la vuelta para dejar sitio a la frase
        image = ImageOps.mirror(image)
    image = ImageEnhance.Contrast(ImageEnhance.Color(image).enhance(.92)).enhance(1.08)
    # Luz de tarde: ámbar en las luces y azul noche en las sombras.
    tone = ImageOps.colorize(image.convert("L"), "#0d1238", "#ffe9c4", "#b0724a")
    image = Image.blend(image, tone, .16 if scene else .38)  # en una escena manda la luz natural
    veil = Image.new("L", (width, 1))
    if scene:
        veil.putdata([int(255 * min(1, max(0, (room + 175 - x) / 170))) for x in range(width)])  # tapa del todo el borde de la foto
    else:
        veil.putdata([int(246 * min(1, max(0, 1.12 - (x / (width * .74)) ** 1.7))) for x in range(width)])
    image = Image.composite(Image.new("RGB", SIZE, "#0f1440"), image, veil.resize(SIZE))
    floor = Image.new("L", (1, height))
    floor.putdata([int((120 if scene else 190) * max(0, (y / height - .62) / .38) ** 1.4) for y in range(height)])
    image = Image.composite(Image.new("RGB", SIZE, "#0f1440"), image, floor.resize(SIZE))

    draw = ImageDraw.Draw(image, "RGBA")
    lines, font = _fit_text(draw, text.strip().rstrip("."), font_path, room + 10 if scene else 700, 4 if scene else 3, 158, 84)
    step = int(font.size * .94)
    y = (height - step * len(lines)) // 2 - 34
    shadow = Image.new("L", SIZE, 0)
    pen = ImageDraw.Draw(shadow)
    for i, line in enumerate(lines):
        pen.text((68, y + i * step + 6), line, font=font, fill=215)
    image.paste("#050821", (0, 0), shadow.filter(ImageFilter.GaussianBlur(11)))
    draw = ImageDraw.Draw(image, "RGBA")
    for i, line in enumerate(lines):
        draw.text((64, y + i * step), line, font=font, fill="#ffc940" if i == len(lines) - 1 else "#fff6e3")

    small, mark = ImageFont.truetype(str(font_path), 40), 4
    window = Image.new("RGBA", (64 * mark, 64 * mark), (0, 0, 0, 0))
    pen = ImageDraw.Draw(window)
    pen.rounded_rectangle((4 * mark, 0, 60 * mark, 63 * mark), 9 * mark, fill="#ffc940")
    pen.rectangle((30 * mark, 0, 34 * mark, 63 * mark), fill="#0f1440")
    pen.rectangle((4 * mark, 29 * mark, 60 * mark, 33 * mark), fill="#0f1440")
    window = window.resize((64, 64), Image.LANCZOS)
    glow = Image.new("L", SIZE, 0)
    ImageDraw.Draw(glow).rounded_rectangle((56, height - 106, 128, height - 34), 16, fill=170)
    image.paste("#ffb52e", (0, 0), glow.filter(ImageFilter.GaussianBlur(24)))
    image.paste(window, (60, height - 102), window)
    draw = ImageDraw.Draw(image, "RGBA")
    draw.text((144, height - 70), channel, font=small, fill="#fff6e3", anchor="lm")
    wide = draw.textlength(label, font=small)
    draw.rounded_rectangle((60, 46, 60 + wide + 44, 106), 30, fill=(255, 201, 64, 255))
    draw.text((82 + wide / 2, 75), label, font=small, fill="#0f1440", anchor="mm")
    for quality in (93, 85, 75):
        image.save(target, "JPEG", quality=quality)
        if target.stat().st_size < 2_000_000:
            break
    return target


def build_doll_cover(drawing: Path, text: str, font_path: Path, target: Path, vertical: bool = False) -> Path:
    """Portada de las historias con muñecos: el dibujo con sus colores y la frase muy grande; en la última línea, el amarillo del canal.

    En horizontal los personajes van a la derecha y la frase a la izquierda. En vertical, la frase va abajo, dentro del cuadrado que enseña Instagram."""
    width, height = (1080, 1920) if vertical else SIZE
    with Image.open(drawing) as source:
        image = ImageOps.fit(source.convert("RGB"), (width, height), Image.LANCZOS, centering=(.5, .4))
    image = ImageEnhance.Color(ImageEnhance.Contrast(image).enhance(1.06)).enhance(1.12)
    veil = Image.new("L", (1, height) if vertical else (width, 1))
    if vertical:
        veil.putdata([int(205 * min(1, max(0, (y / height - .5) / .26))) for y in range(height)])
    else:
        veil.putdata([int(215 * min(1, max(0, 1 - (x / (width * .6)) ** 2))) for x in range(width)])
    image = Image.composite(Image.new("RGB", image.size, "#1c1030"), image, veil.resize(image.size))

    def bold(size: int) -> ImageFont.FreeTypeFont:
        font = ImageFont.truetype(str(font_path), size)
        font.set_variation_by_axes([800])
        return font

    draw, words = ImageDraw.Draw(image), text.strip().rstrip(".").split()
    room, rows, size = (940, 3, 190) if vertical else (650, 3, 170)

    def wrap(font: ImageFont.FreeTypeFont, limit: float) -> list[str]:
        lines = [""]
        for word in words:
            attempt = f"{lines[-1]} {word}".strip()
            if lines[-1] and draw.textlength(attempt, font=font) > limit:
                lines.append(word)
            else:
                lines[-1] = attempt
        return lines

    while True:
        font = bold(size)
        lines = wrap(font, room)
        if size <= 70 or (len(lines) <= rows and max(draw.textlength(line, font=font) for line in lines) <= room):
            break
        size -= 4
    for limit in range(room, 200, -20):  # líneas parejas: que no quede una palabra suelta al final
        tighter = wrap(font, limit)
        if len(tighter) > len(lines) or max(draw.textlength(line, font=font) for line in tighter) > limit:
            break
        lines = tighter
    step = int(size * .98)
    middle = height * (.69 if vertical else .5)
    top = middle - step * (len(lines) - 1) / 2
    shadow = Image.new("L", image.size, 0)
    spots = [((width / 2, top + i * step) if vertical else (56, top + i * step), line) for i, line in enumerate(lines)]
    anchor = "mm" if vertical else "lm"
    for (x, y), line in spots:
        ImageDraw.Draw(shadow).text((x, y + 8), line, font=font, fill=230, anchor=anchor)
    image.paste("#0d0618", (0, 0), shadow.filter(ImageFilter.GaussianBlur(12)))
    draw = ImageDraw.Draw(image)
    for i, ((x, y), line) in enumerate(spots):
        draw.text((x, y), line, font=font, fill="#ffd043" if i == len(spots) - 1 else "#ffffff", anchor=anchor, stroke_width=max(4, size // 26), stroke_fill="#1c1030")
    for quality in (93, 85, 75):
        image.save(target, "JPEG", quality=quality)
        if target.stat().st_size < 2_000_000:
            break
    return target
