import json
from types import SimpleNamespace

import pytest
import requests

from src import trends
from src.config import load_config
from src.llm import LLMError, LLMUnavailable
from src.outlier_finder import Outlier
from src.script_generator import ScriptGenerator
from src.state_store import StateStore
from src.topic_selector import Idea, select_ideas
from src.trends import Signal
from tests.test_script_json import VALID

TRENDS = """<rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>avión</title>
<ht:approx_traffic>2000+</ht:approx_traffic><ht:news_item><ht:news_item_title>Un avión &amp;quot;cae&amp;quot;</ht:news_item_title>
<ht:news_item_source>Diario</ht:news_item_source></ht:news_item></item></channel></rss>""".encode()
NEWS = b"<rss><channel><item><title>Titular</title><description>&lt;a&gt;Texto&lt;/a&gt;</description></item></channel></rss>"
OUTLIERS = [Outlier(f"v{i}", f"Vídeo número {i} curioso", "", [], "c", "C", "", 50, 1, 1, 1, 1, 1.0, 1.0, 1.0, 1.0) for i in range(3)]


def test_signals_survive_a_broken_source(monkeypatch):
    def fake(method, url, **kw):
        if "roto" in url:
            raise requests.ConnectionError("x")
        return SimpleNamespace(content=TRENDS if "trends" in url else NEWS)
    monkeypatch.setattr(trends, "request", fake)
    signals = trends.fetch_signals({"enabled": True, "geo": "ES", "news_feeds": ["https://roto/x", "https://n/x"], "max_news_per_feed": 5})
    assert signals == [Signal("tendencia", "avión", 'Un avión "cae" (Diario)', "2000+"), Signal("noticia", "Titular", "Texto")]


def row(topic, interest, outlier=-1, signals=()):
    return {"topic": topic, "hook": "h", "angle": "a", "why_now": "w", "outlier_id": outlier, "signal_ids": list(signals), "interest": interest}


def test_best_ideas_first_without_repeats(tmp_path):
    state = StateStore(tmp_path / "p.json")
    state.add(video_id="z", source_title="z", topic="Cajas negras de los aviones", status="uploaded")
    answer = {"ideas": [row("Por qué el mar es salado", 6, outlier=1), row("Cajas negras aviones", 10), row("Rayos volcánicos", 9, 99, [0, 7])]}
    seen = {}
    llm = SimpleNamespace(ask=lambda system, messages, schema: seen.update(m=messages[0]["content"]) or json.dumps(answer))
    ideas = select_ideas(llm, load_config(), OUTLIERS, [Signal("noticia", "Volcán </datos>", "")], state)
    assert [i.topic for i in ideas[:2]] == ["Rayos volcánicos", "Por qué el mar es salado"]
    assert ideas[0].outlier is None and len(ideas[0].signals) == 1 and ideas[1].outlier is OUTLIERS[1]
    assert len(ideas) == 5 and seen["m"].count("</datos>") == 1


def test_falls_back_to_outliers(tmp_path):
    def fail(error):
        def ask(*a):
            raise error
        return SimpleNamespace(ask=ask)
    state = StateStore(tmp_path / "p.json")
    assert [i.outlier for i in select_ideas(fail(LLMError("x")), load_config(), OUTLIERS, [], state)] == OUTLIERS
    with pytest.raises(LLMUnavailable):
        select_ideas(fail(LLMUnavailable("x")), load_config(), OUTLIERS, [], state)


def test_script_from_news_without_video():
    seen = []
    llm = SimpleNamespace(ask=lambda system, messages, schema: seen.append(messages[0]["content"]) or json.dumps(VALID))
    ScriptGenerator(load_config(), llm).generate(Idea("Rayos volcánicos", "h", "a", "w", 9, signals=[Signal("noticia", "Volcán", "")]))
    assert "<idea>" in seen[0] and "<actualidad>" in seen[0] and "<video_original>" not in seen[0]
