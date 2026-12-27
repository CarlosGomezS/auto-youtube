import random

import pytest

from src.config import apply_theme, load_config
from src.experiment import choose_theme, report
from src.themes import THEMES

OPTS = {"themes": ["a", "b", "c"], "min_videos": 2, "min_days": 2, "explore": 0.2}


def video(kind, views, days=5):
    return {"tipo": kind, "vistas": views, "dias": days}


def test_tests_every_type_equally_first():
    recent = []
    for _ in range(9):
        recent.append(choose_theme(OPTS, [], recent)[0])
    assert sorted(recent) == list("aaabbbccc") and recent[:3] == ["a", "b", "c"]


def test_young_videos_do_not_decide():
    results = [video(k, 900 if k == "a" else 5, days=1) for k in "aabbcc"]
    assert "prueba" in choose_theme(OPTS, results, list("aabbcc"))[1]


def test_winner_takes_most_and_one_viral_does_not_decide():
    results = [video("a", 1), video("a", 90_000), video("a", 2), video("b", 300), video("b", 400), video("c", 10), video("c", 20)]
    picks = [choose_theme(OPTS, results, list("aabbcc"), random.Random(i))[0] for i in range(400)]
    assert 0.7 < picks.count("b") / 400 < 0.9 and set(picks) == {"a", "b"}  # entre los demás, el que más espera
    assert "| b | 2 | 2 | 350 |" in report(OPTS, results)[3]


@pytest.mark.parametrize("form", ["short", "long"])
def test_every_configured_type_is_ready(form, monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", form)
    values = dict(language="es", today="hoy", min_words=1, max_words=2, format_rules="x", channel="c", count=5)
    for name in load_config()["experiment"]["themes"]:
        cfg = load_config()
        apply_theme(cfg, name)
        assert cfg["content"]["theme"] == name and cfg["content"]["keywords"]
        theme = THEMES[name]
        assert "{" not in theme.script.format(**values) + theme.selector.format(**values)
        assert theme.styles and theme.fields


def test_documentary_changes_the_edit(monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", "long")
    cfg = load_config()
    apply_theme(cfg, "documental")
    assert cfg["sleep"]["minutes"] == 14 and cfg["sleep"]["label"] == "" and cfg["render"]["grade"] == "warm"
