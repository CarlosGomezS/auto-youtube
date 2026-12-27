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


def row(topic, interest, outlier=-1, signals=(), field="historia"):
    return {"field": field, "topic": topic, "hook": "h", "angle": "a", "why_now": "w", "outlier_id": outlier, "signal_ids": list(signals), "interest": interest}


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


def test_rotation_and_field_variety(tmp_path):
    from src.themes import THEMES
    from src.variety import least_recent
    STYLES = THEMES["emotivo"].styles
    assert least_recent(["a", "b", "c"], ["a", "b", None]) == "c"
    assert least_recent(["a", "b"], ["b", "a", "b"]) == "a"
    state, seen = StateStore(tmp_path / "p.json"), []
    for i in range(len(STYLES)):
        style = least_recent(list(STYLES), state.recent("style"))
        seen.append(style)
        state.add(video_id=str(i), source_title=f"s{i}", topic=f"asunto{i}", status="uploaded", style=style, field="universo")
    assert sorted(seen) == sorted(STYLES)
    answer = {"ideas": [row("Agujeros negros", 10, field="universo"), row("Vikingos", 7)]}
    llm = SimpleNamespace(ask=lambda *a: json.dumps(answer))
    assert select_ideas(llm, load_config(), [], [], state)[0].topic == "Vikingos"


def test_learns_from_own_videos(tmp_path):
    from src.outlier_finder import OutlierFinder
    from src.quota import QuotaTracker
    state, cfg = StateStore(tmp_path / "p.json"), load_config()
    state.add(video_id="a", source_title="b", topic="c", status="uploaded", youtube_id="yt1")
    item = {"id": "yt1", "snippet": {"title": "Mi vídeo", "publishedAt": "2026-01-01T00:00:00Z"}, "statistics": {"viewCount": "900"}}
    api = SimpleNamespace(videos=lambda: SimpleNamespace(list=lambda **k: SimpleNamespace(execute=lambda num_retries: {"items": [item]})))
    rows = OutlierFinder(cfg, api, QuotaTracker(tmp_path / "q.json", cfg["quota"]), state).own_results()
    assert rows[0]["titulo"] == "Mi vídeo" and rows[0]["vistas"] == 900


def test_previous_twists_reach_editor_and_writer(tmp_path):
    state, seen = StateStore(tmp_path / "p.json"), []
    state.add(video_id="a", source_title="b", topic="hucha", status="uploaded", title="La hucha", twist="Monedas con una nota")
    llm = SimpleNamespace(ask=lambda system, messages, schema: seen.append(messages[0]["content"]) or json.dumps(
        VALID if "scenes" in schema["properties"] else {"ideas": [row("Un tren", 9)]}))
    idea = select_ideas(llm, load_config(), [], [], state)[0]
    ScriptGenerator(load_config(), llm).generate(idea, "carta", state.recent_stories())
    assert all("Monedas con una nota" in text for text in seen[:2])


def test_worn_out_resources_go_last(tmp_path):
    state = StateStore(tmp_path / "p.json")
    state.add(video_id="a", source_title="b", topic="hucha vieja", status="uploaded", title="La hucha de mi abuelo", twist="x")
    answer = {"ideas": [row("El reloj del abuelo", 10, field="amistad"), row("Dos hermanos sin hablarse", 7, field="hermanos")]}
    ideas = select_ideas(SimpleNamespace(ask=lambda *a: json.dumps(answer)), load_config(), [], [], state)
    assert [i.topic for i in ideas] == ["Dos hermanos sin hablarse", "El reloj del abuelo"]


def test_clips_are_not_reused_between_videos(tmp_path):
    from src.visuals import Asset, VisualLibrary
    state = StateStore(tmp_path / "p.json")
    state.add(video_id="a", source_title="b", topic="c", status="uploaded", clips=["v1"])
    asset = [Asset(f"v{i}", "u", "video", "A", "p") for i in (1, 2)]
    library = VisualLibrary({"fallback_query": "x", "avoid": state.recent_clips()}, (10, 20), tmp_path,
                            SimpleNamespace(search=lambda q, p: asset))
    import src.visuals as visuals
    original, visuals.download = visuals.download, lambda url, target: target
    try:
        library.get("q", 0)
    finally:
        visuals.download = original
    assert list(library.credits) == ["v2"]
