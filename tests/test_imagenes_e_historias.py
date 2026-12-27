"""La imagen tiene que cuadrar con la frase, y los largos son historias completas."""
import json

from src import visual_match
from src.config import apply_theme, load_config
from src.long_script import LongScriptGenerator, validate_story
from src.script_generator import capitalize
from src.state_store import StateStore
from src.story_memory import StoryMemory, sketch
from src.themes import EMOTIVE_FIELDS, FAMILY_FIELDS
from src.topic_selector import Idea
from src.visuals import Asset, VisualLibrary

OPTS = {"candidates": 5, "batch": 2, "rounds": 3}


class Stock:
    def search(self, query, portrait):
        return [Asset(f"{query}-{i}", "u", "video", "A", "p", query, "t") for i in range(3)]


class Eyes:
    """Rechaza todo lo de «mala» y propone otra búsqueda."""

    def look(self, system, parts, schema):
        self.images = sum(isinstance(p, bytes) for p in parts)
        scenes = [p for p in parts if isinstance(p, str) and p.startswith("ESCENA")]
        return json.dumps({"scenes": [
            {"scene": int(p.split()[1].rstrip(".")), "fits": [] if "mala" in p else [2, 9], "better_query": "buena" if "mala" in p else ""}
            for p in scenes]})


def library(tmp_path):
    return VisualLibrary({"fallback_query": "f"}, (1080, 1920), tmp_path, Stock())


def test_images_are_checked_and_searched_again(tmp_path, monkeypatch):
    monkeypatch.setattr(visual_match, "_thumbnail", lambda asset: b"\xff\xd8")
    monkeypatch.setattr("src.visuals.download", lambda url, target: target.write_bytes(b"x"))
    lib = library(tmp_path)
    eyes = Eyes()
    assert visual_match.match_scenes(eyes, lib, [("a", "mano"), ("b", "mala"), ("c", "mar")], OPTS) == 3
    assert eyes.images == 3 and lib.chosen[1][0].uid == "buena-1"
    lib.get("mala", 0, 1)
    assert "buena-1" in lib.used  # se usa el plano revisado, no el de la búsqueda original


def test_without_vision_the_video_still_works(tmp_path):
    lib = library(tmp_path)
    assert visual_match.match_scenes(None, lib, [("a", "mano")], OPTS) == 0

    class Blind:
        def look(self, *args):
            return "esto no es json"
    assert visual_match.match_scenes(Blind(), lib, [("a", "mano")], OPTS) == 0


def story(words=22, scenes=14, seed=0):
    text = ("Julián abrió la panadería a las cinco, como cada mañana, y dejó una barra más en el mostrador para quien llegó sin nada " * 2).split()
    mark = lambda i: " ".join(f"palabra{chr(97 + seed)}{chr(97 + i)}{chr(97 + k)}" for k in range(6))
    return {"scenes": [{"text": " ".join(text[:words]) + " " + mark(i) + ".", "visual_query": f"bread {i}"} for i in range(scenes)]}


def test_long_video_is_a_collection_of_stories(monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", "long")
    cfg = load_config()
    apply_theme(cfg, "historias")
    count = cfg["sleep"]["chapters"]
    outline = {"suitable": True, "unsuitable_reason": "", "topic": "Reencuentros", "fiction": True, "original_angle": "x",
               "title_variants": [f"Historias emotivas de reencuentros {i}" for i in "abc"], "title": "Historias emotivas de reencuentros a",
               "description": "Ocho historias.\n#historias", "tags": ["a", "b", "c"], "thumbnail_text": "Volver a verte",
               "thumbnail_query": "empty station", "chapters": [{"title": f"La estación {i}", "summary": "s", "visual_queries": []}
                                                                for i in range(count)]}
    asked = []

    class Writer:
        def ask(self, system, messages, schema):
            asked.append(system)
            return json.dumps(outline if len(asked) <= 2 else story(seed=len(asked)))
    script = LongScriptGenerator(cfg, Writer()).generate(Idea("t", "g", "a", "p", 9, "campo"))
    assert len(asked) == count + 2 and "Castellano de España" in asked[0]
    first = script["chapters"][0]
    assert first["paragraphs"][0] == "La estación 0." and len(first["paragraphs"]) == len(first["visual_queries"]) == 15
    assert script["footer"].startswith("Relato de ficción")


def test_story_limits():
    assert validate_story(story(), 200, True) == []
    assert validate_story(story(scenes=3), 200, True)
    assert "demasiado largas" in validate_story({"scenes": [{"text": "Él " + "camina " * 60, "visual_query": "a"}] * 4}, 100, False)[0]


def test_repeated_stories_and_missing_capitals():
    text = " ".join(s["text"] for s in story()["scenes"])
    assert "repite otra" in validate_story(story(), 200, True, [text])[0]
    assert validate_story(story(seed=5), 200, True, [text]) == []
    assert capitalize("¿por qué? era ella. sí… quizá") == "¿Por qué? Era ella. Sí… Quizá"


def test_memory_is_shared_and_rotates_worlds(tmp_path):
    short, long = StateStore(tmp_path / "s.json"), StateStore(tmp_path / "l.json")
    text = "Aurora conducía el autobús nocturno de Zamora y encendía las luces largas delante del hospital cada madrugada"
    short.add(video_id="a", source_title="a", topic="a", status="uploaded", title="Corto", twist="Su madre esperaba", field="vecinos",
              sketch=sketch(text))
    long.add(video_id="b", source_title="b", topic="b", status="uploaded", title="Largo", field="gente del mar",
             stories=[{"title": "El faro", "plot": "Un farero espera", "sketch": sketch("El farero Anselmo encendía cada noche una linterna azul mirando barcos")}])
    memory = StoryMemory([short.path, long.path])
    assert [s["titulo"] for s in memory.summaries()] == ["Corto", "El faro"]
    assert memory.repeats("Cada madrugada Aurora encendía las luces largas del autobús nocturno delante del hospital de Zamora") == "Corto"
    assert memory.repeats("El farero Anselmo encendía siempre su linterna mirando los barcos") == "El faro"
    assert memory.repeats("Dos músicos callejeros comparten paraguas, bocadillo y escenario durante treinta otoños") == ""
    fields = memory.fields(EMOTIVE_FIELDS, FAMILY_FIELDS)
    assert len(fields) == 8 and not {*FAMILY_FIELDS, "vecinos", "gente del mar"} & set(fields)
