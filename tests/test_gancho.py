"""El corto gancho: a qué largo manda, cuándo, y que lo ya escrito sea válido."""
import json
from datetime import datetime, timezone
from types import SimpleNamespace as N

from src import teaser
from src.config import ROOT
from src.script_generator import finalize, validate_script

NOW = datetime(2026, 12, 29, 9, 0, tzinfo=timezone.utc)


def long(video, plan, **more):
    return {"status": "uploaded", "youtube_id": video, "title": video, "text": "Trama", "theme": "novela", "date": "2026-12-28T10:00:00+00:00", "plan": {"youtube": plan}, **more}


def test_only_points_to_a_long_that_is_already_public():
    longs = [long("ayer", "2026-12-28T17:10:00+00:00"), long("esta_tarde", "2026-12-29T17:10:00+00:00")]
    early, late = {"youtube": "2026-12-29T13:10:00+00:00", "tiktok": "2026-12-29T18:00:00+00:00"}, {"youtube": "2026-12-29T19:10:00+00:00"}
    assert teaser.choose(longs, [], early, NOW)["youtube_id"] == "ayer"
    assert teaser.choose(longs, [], late, NOW)["youtube_id"] == "esta_tarde"
    assert teaser.choose([long("x", "2026-12-28T17:10:00+00:00", cancelled=True), long("viejo", "2026-12-20T17:10:00+00:00")], [], early, NOW) is None


def test_one_a_day_and_never_twice_for_the_same_long():
    longs, moments = [long("ayer", "2026-12-28T17:10:00+00:00")], {"youtube": "2026-12-29T13:10:00+00:00"}
    made = {"status": "uploaded", "teaser_of": "otro", "date": "2026-12-29T08:30:00+00:00"}
    assert teaser.choose(longs, [made], moments, NOW) is None
    assert teaser.choose(longs, [{**made, "date": "2026-12-28T08:30:00+00:00"}], moments, NOW)
    assert teaser.choose(longs, [{**made, "teaser_of": "ayer", "date": "2026-12-28T08:30:00+00:00"}], moments, NOW) is None


def test_written_teasers_are_sound_and_match_a_long():
    titles = {json.loads(p.read_text(encoding="utf-8"))["title"] for p in (ROOT / "guiones").glob("*.json")}
    for path in teaser.FOLDER.glob("*.json"):
        s = json.loads(path.read_text(encoding="utf-8"))
        assert s["de"] in titles and s["scenes"][-1]["narration"] == teaser.ENDING and all(x["clips"] for x in s["scenes"])
        _, script = teaser.prepared({"title": s["de"]})
        base = {k: v for k, v in script.items()} | {"analysis": dict.fromkeys(("why_it_worked", "curiosity_gap", "pacing", "title_structure"), "")}
        base["scenes"] = [{k: x[k] for k in ("narration", "visual_query")} for x in s["scenes"]]
        assert validate_script(base, min_words=80, max_words=120, spanish=True) == []
        done = teaser.point_to(finalize(script, "Pie."), {"title": s["de"]})
        assert s["de"] in done["description"] and "Relato de ficción" in done["description"]


def test_the_ai_writes_it_without_the_ending():
    asked = {}
    def generate(idea, brief=""):
        asked.update(idea=idea, brief=brief)
        return {"scenes": [{"narration": "Hola.", "visual_query": "old car"}], "description": "D"}
    _, script = teaser.write(N(generate=generate), {"title": "T", "text": "Trama", "field": "f"})
    assert "Trama" in asked["idea"].angle and "NO se cuenta" in asked["idea"].angle and "GANCHO" in asked["brief"]
    assert script["narration_script"] == "Hola. " + teaser.ENDING and len(script["visual_queries"]) == 2
