"""El canal aprende de sus resultados en las tres redes."""
import json
import random
from datetime import datetime, timezone
from types import SimpleNamespace

from src import learning as L

NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)


def entry(i, **extra):
    return {"youtube_id": i, "status": "uploaded", "title": f"Historia {i}", "date": "2026-12-27T10:00:00+00:00", "theme": "emotivo",
            "style": "carta", "field": "vecinos", "sound": "piano", **extra}


def test_gathers_the_three_networks():
    posts = [{"network": "tiktok", "title": "historia a", "url": "u", "sent": "2026-12-28T00:00:00Z", "views": 50, "averageTimeWatched": 20},
             {"network": "instagram", "title": "otro título", "url": "u", "sent": "2026-12-28T00:00:00Z", "views": 9},
             {"network": "instagram", "title": "historia a", "url": "u", "sent": "2026-12-28T00:00:00Z"}]
    rows = L.gather([entry("a"), entry("b")], [{"id": "a", "vistas": 10, "me_gusta": 1, "dias": 3}], posts, {"Otro título": "b"}, NOW)
    assert rows[0]["networks"]["instagram"]["views"] is None and rows[0]["networks"]["tiktok"]["watch"] == 20
    assert rows[1]["networks"]["instagram"]["views"] == 9


def video(style, views, days=3, watch=0, network="youtube"):
    return {"style": style, "field": "x", "sound": "y", "title": style, "text": "", "networks": {network: {"days": days, "views": views, "watch": watch}}}


def test_only_youtube_decides_the_score():
    rows = L.score([video("a", 1000), video("b", 100), video("c", 10), video("nuevo", 5, days=.2),
                    video("d", 40, network="instagram"), video("e", 10, network="instagram"), video("f", 10, network="instagram")])
    marks = {r["style"]: r["score"] for r in rows}
    assert marks["a"] > 1 and marks["b"] == 0 and marks["c"] < -1 and marks["nuevo"] is None
    assert marks["d"] is None and rows[4]["networks"]["instagram"]["mark"] > .5  # se mide para la app, pero no decide
    ignored = [video(s, v) for s, v in (("a", 1000), ("b", 100), ("c", 10))]
    ignored[0]["networks"]["tiktok"] = {"days": 3, "views": 0, "watch": 0}
    assert L.score(ignored)[0]["score"] == marks["a"]
    longer = L.score([video("ven", 100, watch=30), video("huyen", 100, watch=8), video("normal", 100, watch=15)])
    assert longer[0]["score"] > longer[2]["score"] > longer[1]["score"]


def test_choice_waits_for_data_then_prefers_what_works():
    few = L.score([video("a", 100)] * 3)
    assert L.choose(["a", "b"], "style", few, [], lambda o, r: "turno") == "turno"
    rows = L.score([video("carta", 900) for _ in range(6)] + [video("objeto", 30) for _ in range(6)] + [video("gesto", 100) for _ in range(3)])
    rng = random.Random(1)
    picks = [L.choose(["carta", "objeto", "gesto", "sin probar"], "style", rows, ["objeto"], None, rng) for _ in range(300)]
    assert picks.count("carta") > 150 and picks.count("sin probar") > 5 and "objeto" not in picks


def test_lessons_reach_the_writers(tmp_path, monkeypatch):
    for name in ("RESULTS", "LESSONS"):
        monkeypatch.setattr(L, name, tmp_path / f"{name}.json")
    monkeypatch.setattr(L, "TRENDS", tmp_path)
    seen = []

    class Analyst:
        def ask(self, system, messages, schema):
            seen.append(messages[0]["content"])
            return json.dumps({"resumen": "r", "repetir": ["abrir con un gesto"], "evitar": [], "probar": ["amistad"]})
    assert L.write_lessons(Analyst(), "short") is None
    outlier = SimpleNamespace(title="Ajeno", views=9, ratio_median=5, published_at="2026-12-20T00:00:00Z", duration_seconds=40)
    L.remember_trends("short", [outlier, outlier])
    L.RESULTS.write_text(json.dumps({"short": L.score([video("a", v) for v in (60, 90, 500, 900)])}))
    assert L.write_lessons(Analyst(), "short")["videos"] == 4 and "Ajeno" in seen[0]
    assert L.lessons_for("short") == {"repetir": ["abrir con un gesto"], "probar": ["amistad"]} and L.lessons_for("long") == {}


def test_un_cero_sin_medir_no_cuenta_como_cero():
    post = {"updated": "2026-12-27T13:13:39.883Z", "sent": "2026-12-27T13:15:22.944Z", "views": 0}
    assert not L.measured(post)
    assert not L.measured({**post, "updated": None})
    assert L.measured({**post, "updated": "2026-12-28T04:00:00.000Z"})
