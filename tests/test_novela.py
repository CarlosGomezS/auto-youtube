"""Una sola historia de media hora: guion por capítulos, planos y miniatura fija."""
import json

import pytest
from PIL import Image, ImageStat

from src.config import ROOT, apply_theme, load_config
from src.main import story_details
from src.novel_script import NovelScriptGenerator, repeated
from src.script_generator import ScriptError
from src.thumbnail import build_story_thumbnail
from src.topic_selector import Idea
from src.visual_match import choose_cover
from src.visuals import Asset


class Writer:
    def __init__(self):
        self.asked = []

    def ask(self, system, messages, schema):
        text, keys = messages[0]["content"], set(schema["properties"])
        self.asked.append(text)
        if "world" in keys:
            titles = ["Cada domingo ponía un plato de más en la mesa", "Nadie se atrevía a preguntar por la silla vacía", "La silla que mi madre guardó veinte años"]
            return json.dumps({"suitable": True, "unsuitable_reason": "", "topic": "La silla vacía", "fiction": True, "original_angle": "Una silla que nadie ocupa", "title_variants": titles,
                               "title": titles[0], "description": "Una silla que nadie ocupa.\n\n¿A quién esperas tú?\n#historias #emociones #familia", "tags": ["historias", "emociones", "familia", "relatos"],
                               "thumbnail_text": "La silla de Julián", "thumbnail_query": "old woman window", "world": "Carmen tiene setenta años. " * 20, "protagonist_look": "old woman blue cardigan", "minutes": getattr(self, "minutes", 30), "hook": "Cada domingo, Carmen ponía un plato de más. " * 5,
                               "chapters": [{"title": f"Capítulo {i}", "summary": f"Pasa algo {i}.", "visual_queries": []} for i in range(10)]})
        if "cut" in keys:
            return json.dumps({"cut": [{"chapter": 1, "scene": 2}, {"chapter": 2, "scene": 5}, {"chapter": 10, "scene": 4}], "weak": [{"chapter": 6, "fix": "Que Carmen abra la puerta"}]})
        if "problems" in keys:
            return json.dumps({"problems": [{"chapter": 4, "fix": "Carmen no puede saber lo de la carta todavía"}]})
        self.pages = getattr(self, "pages", 0) + 1
        return json.dumps({"scenes": [{"text": self.line(i), "visual_query": "old woman hands cup", "pause": "short" if i == 3 else ""} for i in range(20)]})

    def line(self, i):
        word = f"p{self.pages}n{i}"
        return " ".join(f"cañón{word}x{k}" if k % 3 else f"después{word}" for k in range(24)).capitalize() + "."


def test_one_story_by_chapters(monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", "long")
    cfg = load_config()
    apply_theme(cfg, "novela")
    writer = Writer()
    script = NovelScriptGenerator(cfg, writer).generate(Idea(topic="La silla"), "ausencia")
    assert len(script["chapters"]) == 10 and [len(c["paragraphs"]) for c in script["chapters"]] == [20, 19] + [20] * 8 and all(len(c["paragraphs"]) == len(c["visual_queries"]) == len(c["pauses"]) for c in script["chapters"])
    assert len(writer.asked) == 2 + 10 + 1 + 1 + 1 + 1 and "un plato de más" in writer.asked[2] and "NO lo repitas" in writer.asked[3] and "Carmen no puede saber" in writer.asked[-3] and "abra la puerta" in writer.asked[-1]
    assert script["footer"].startswith("Relato de ficción")
    details = story_details(script, "long")
    assert len(details["stories"]) == 1 and details["stories"][0]["title"] == script["title"]


def test_cover_photo_is_chosen_by_looking(monkeypatch):
    from src import visual_match
    monkeypatch.setattr(visual_match, "_thumbnail", lambda a: b"\xff\xd8")
    photos = [Asset(f"i{i}", "u", "image", "a", "p", "", "t") for i in range(3)]

    class Library:
        used = {"i0"}

        class provider:
            photos = staticmethod(lambda q: photos if q == "otra" else photos[:1])

    class Looker:
        def look(self, system, parts, schema):
            return json.dumps({"best": 2, "subject_x": 20, "better_query": ""})
    assert choose_cover(Looker(), Library, ["primera", "otra"], "x", "y") == (photos[2], 0.2)
    assert choose_cover(None, Library, ["otra"], "x", "y") is None


def test_the_person_always_ends_on_the_right(tmp_path):
    photo = Image.new("RGB", (1600, 1000), "#303030")
    photo.paste("white", (200, 200, 440, 1000))  # la «persona», a la izquierda
    photo.save(tmp_path / "f.jpg")
    out = build_story_thumbnail(tmp_path / "f.jpg", "Nadie fue a buscarla", ROOT / "assets/fonts/CrimsonText-SemiBold.ttf", tmp_path / "m.jpg", "Historia completa", 0.2)
    image = Image.open(out).convert("L")
    assert image.size == (1280, 720)
    assert ImageStat.Stat(image.crop((880, 250, 980, 400))).mean[0] > ImageStat.Stat(image.crop((1200, 250, 1270, 400))).mean[0] + 40


def test_a_short_page_is_continued_not_thrown_away(monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", "long")
    cfg = load_config()
    apply_theme(cfg, "novela")

    class Brief(Writer):
        def ask(self, system, messages, schema):
            data = json.loads(super().ask(system, messages, schema))
            if "scenes" in data:
                data["scenes"] = data["scenes"][:8]
            return json.dumps(data)
    script = NovelScriptGenerator(cfg, Brief()).generate(Idea(topic="La silla"), "ausencia")
    assert all(len(c["paragraphs"]) in (23, 24) for c in script["chapters"])


def test_a_story_that_repeats_itself_never_gets_out(monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", "long")
    cfg = load_config()
    apply_theme(cfg, "novela")

    class Parrot(Writer):
        def line(self, i):
            return f"Adela repasa con cera la hendidura número {i} de la mesa principal de la biblioteca municipal del pueblo viejo cada martes por la mañana."
    with pytest.raises(ScriptError):
        NovelScriptGenerator(cfg, Parrot()).generate(Idea(topic="La silla"), "ausencia")
    told = ["Ningún vecino comprende por qué insiste tanto en proteger una imperfección menor de la madera vieja."]
    assert repeated(["Ningún vecino comprende por qué insiste tanto en proteger una imperfección menor de la madera vieja y castigada."], told)
    assert not repeated(["Tomás dejó el abrigo en la silla y preguntó si quedaba café."], told)


def test_written_stories_go_first_and_are_sound():
    from types import SimpleNamespace
    from src.main import ready_script
    for path in (ROOT / "guiones").glob("*.json"):
        script = json.loads(path.read_text(encoding="utf-8"))
        texts = [p for c in script["chapters"] for p in c["paragraphs"]]
        assert repeated(texts) == [] and 2300 <= sum(len(t.split()) for t in texts) <= 5600 and all(len(t.split()) <= 48 for t in texts)
        assert all(len(c["paragraphs"]) == len(c["visual_queries"]) == len(c["pauses"]) and c["summary"] for c in script["chapters"])
        assert ready_script(SimpleNamespace(entries=[]))[0].topic
    titles = [json.loads(p.read_text(encoding="utf-8"))["title"] for p in (ROOT / "guiones").glob("*.json")]
    assert ready_script(SimpleNamespace(entries=[{"title": t, "status": "uploaded"} for t in titles])) is None


def test_a_simple_story_is_shorter(monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", "long")
    cfg = load_config()
    apply_theme(cfg, "novela")
    writer = Writer()
    writer.minutes = 18
    script = NovelScriptGenerator(cfg, writer).generate(Idea(topic="La silla"), "ausencia")
    assert "unas 313 palabras" in writer.asked[2] and script["title_variants"]
