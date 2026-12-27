import json
from types import SimpleNamespace

import pytest

from src.config import load_config
from src.long_builder import sequence
from src.long_script import LongScriptGenerator, add_chapters, split_paragraphs, validate_outline
from src.script_generator import ScriptError
from src.topic_selector import Idea


@pytest.fixture
def cfg(monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", "long")
    return load_config()


def outline(count):
    return {"suitable": True, "unsuitable_reason": "", "topic": "Una noche en Roma", "fiction": False, "original_angle": "Paseo",
            "title_variants": [f"Una noche en la antigua Roma {i} | Historia para dormir" for i in range(3)],
            "title": "Una noche en la antigua Roma 0 | Historia para dormir", "description": "Roma de noche.\n\n#dormir",
            "tags": ["roma", "dormir", "relax"], "thumbnail_text": "Una noche en Roma", "thumbnail_query": "rome night",
            "chapters": [{"title": f"Capítulo {i}", "summary": "s", "visual_queries": ["a", "b", "c", "d"]} for i in range(count)]}


def test_profiles_change_only_the_long_format(cfg, monkeypatch):
    assert cfg["content"]["theme"] == "dormir" and cfg["state"]["processed_file"].endswith("_long.json")
    assert cfg["voice"]["edge_voices"] and "profiles" not in cfg
    monkeypatch.setenv("VIDEO_FORMAT", "short")
    assert load_config()["content"]["theme"] == "emotivo"


def test_long_script_is_written_in_parts(cfg):
    calls = []

    def ask(system, messages, schema):
        calls.append(messages[0]["content"])
        if "title_variants" in schema["properties"]:
            return json.dumps(outline(14))
        return json.dumps({"chapters": [{"paragraphs": ["La luz caía así, despacio, también sobre el río. " * 10] * 7}] * 2})
    script = LongScriptGenerator(cfg, SimpleNamespace(ask=ask)).generate(Idea("Roma"), "paseo")
    assert len(calls) == 8 and len(script["chapters"]) == 14
    assert "terminaba así" not in calls[1] and "terminaba así" in calls[2]
    assert all(len(p.split()) <= 95 for c in script["chapters"] for p in c["paragraphs"])


def test_short_chapters_are_rejected(cfg):
    def ask(system, messages, schema):
        return json.dumps(outline(14) if "title_variants" in schema["properties"] else {"chapters": [{"paragraphs": ["Así."]}] * 2})
    with pytest.raises(ScriptError, match="palabras"):
        LongScriptGenerator(cfg, SimpleNamespace(ask=ask)).generate(Idea("Roma"), "paseo")


def test_outline_checks():
    assert validate_outline(outline(10), 10, True) == []
    assert validate_outline(outline(9), 10, True)
    assert validate_outline({**outline(10), "thumbnail_text": "La cancion del mar"}, 10, True)


def test_youtube_chapters_format():
    text = add_chapters("Hola.\n\n#dormir #roma", ["Inicio", "El río", "Final"], [0, 275.6, 3725], "Pie")
    assert "00:00 Inicio\n04:35 El río\n1:02:05 Final" in text
    assert text.endswith("Pie\n\n#dormir #roma")


def test_sequence_fills_every_chapter():
    lengths = {"a": 20, "b": 25, "c": 22, "d": 28}
    order = sequence([100, 250], [[("a", 20), ("b", 25)], [("c", 22), ("d", 28)]], 250)
    assert sum(lengths[n] for n in order) >= 250 and set(order[:4]) == {"a", "b"} and order[-1] in "cd"
    assert all(x != y for x, y in zip(order, order[1:]))


def test_split_paragraphs():
    parts = split_paragraphs(["Una frase corta. " * 60])
    assert len(parts) == 2 and all(len(p.split()) <= 95 for p in parts)
