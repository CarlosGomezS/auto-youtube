"""Trozos de los largos, segunda oportunidad, listas, canales a seguir y resumen semanal."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from src import changes, followed, piece_plan, pieces, planner as P, playlists, rescue, settings as S, weekly

NOW = datetime(2027, 1, 4, 13, 47, tzinfo=timezone.utc)  # 14:47 en España


def settings(tmp_path, **more):
    (tmp_path / "a.json").write_text(json.dumps(more), encoding="utf-8")
    return S.load(tmp_path / "a.json", "2027-01-04")


def item(long, n, status="pending", **more):
    base = {"id": f"{long}-{n}", "long": long, "n": n, "title": "t", "field": "vecinos", "sound": "x", "file": "u", "status": status, "failures": 0}
    return {**base, **({"date": NOW.isoformat(), "plan": {"tiktok": "2027-01-04T17:25:00+00:00"}, "posts": {"tiktok": "p"}, "text": "z"} if status == "uploaded" else {}), **more}


def row(i, views, days=3.0, form="short", field="vecinos", **more):
    return {"id": f"video{i:06d}", "youtube_id": f"video{i:06d}", "title": f"Título {i}", "form": form, "field": field, "text": "historia", "score": None,
            "date": (NOW - timedelta(days=days)).isoformat(), "networks": {"youtube": {"views": views, "days": days, "public": True}}, **more}


def test_each_long_has_its_own_file(tmp_path):
    piece_plan.save([item("a", 1), item("b", 0), item("a", 0)], "a", tmp_path)
    piece_plan.save([item("b", 0, "uploaded")], "b", tmp_path)
    assert [i["id"] for i in piece_plan.load(tmp_path)] == ["a-0", "a-1", "b-0"]


def test_daily_amount_of_pieces(tmp_path):
    s = settings(tmp_path, trozos={"tiktok": 1, "instagram": 9})
    assert s["pieces"] == {"tiktok": 1, "instagram": 3} and settings(tmp_path)["pieces"] == {"tiktok": 2, "instagram": 2}
    assert piece_plan.wanted_today([], s, NOW) == ["tiktok", "instagram"]
    assert piece_plan.wanted_today([item("a", 0, "uploaded")], s, NOW) == ["instagram"]
    assert piece_plan.wanted_today([], settings(tmp_path, pausado=True), NOW) == []


def test_pieces_keep_away_from_other_videos_and_take_no_slot(tmp_path, monkeypatch):
    s = settings(tmp_path)
    shorts = [{"status": "uploaded", "date": NOW.isoformat(), "video_hash": "h", "plan": {"tiktok": f"2027-01-04T{h}:00:00+00:00"}} for h in ("17", "20")]
    monkeypatch.setattr(P, "_entries", lambda form: shorts)
    when = datetime.fromisoformat(piece_plan.best_moment([], s, ["tiktok"], NOW)["tiktok"])
    assert when > NOW and all(abs((when - datetime.fromisoformat(e["plan"]["tiktok"])).total_seconds()) >= 75 * 60 for e in shorts)
    entries = piece_plan.as_entries([item("a", 0, "uploaded"), item("a", 1)])
    assert len(entries) == 1 and P.made_today(entries, NOW) == 0 and entries[0]["piece"] == "a"


def test_next_piece_changes_long_and_prefers_what_works():
    items = [item("a", 0, "uploaded"), item("a", 1), item("b", 0), item("c", 0)]
    assert pieces.pick(items, {"c": 500, "b": 3})["id"] == "c-0"
    assert pieces.pick([item("a", 0, "uploaded"), item("a", 1)], {})["id"] == "a-1" and pieces.pick([], {}) is None


def test_second_chance_only_for_the_weak_ones():
    rows = [row(i, v) for i, v in enumerate((400, 500, 300, 600, 20, 100))] + [row(7, 0, days=1), row(8, 5, days=30)]
    assert [r["id"] for r in rescue.candidates(rows, {}, NOW)] == ["video000004", "video000005"]
    assert [r["id"] for r in rescue.candidates(rows, {"video000004": {}}, NOW)] == ["video000005"]
    assert rescue.candidates(rows[:4], {}, NOW) == []


def test_second_chance_changes_and_measures(tmp_path, monkeypatch):
    class LLM:
        def ask(self, *a):
            return json.dumps({"title": "  por qué dejaba el pan en la puerta equivocada. ", "why": "Empieza por el misterio"})
    done = []
    monkeypatch.setattr(rescue, "FILE", tmp_path / "r.json")
    monkeypatch.setattr(changes, "FOLDER", tmp_path / "c")
    monkeypatch.setattr(rescue.owner, "session", lambda kind: object())
    monkeypatch.setattr(rescue.manage, "on_youtube", lambda s, v, a, t, w: done.append((v, t)))
    rows = [row(i, v) for i, v in enumerate((400, 500, 300, 600, 20, 100, 90))]
    tried = rescue.run(LLM(), {"short": rows}, True, NOW)
    assert done == [("video000004", "Por qué dejaba el pan en la puerta equivocada"), ("video000006", "Por qué dejaba el pan en la puerta equivocada")]
    assert changes.load(tmp_path / "c")["video000004"]["title"].startswith("Por qué")
    rescue.run(LLM(), {"short": rows}, True, NOW)
    assert len(done) == 2  # como mucho dos al día, y nunca dos veces el mismo
    rows[4]["networks"]["youtube"]["views"] = 220
    rescue.measure(tried, rows, NOW + timedelta(days=4))
    assert tried["video000004"]["resultado"] == "mejor" and tried["video000004"]["visitas_despues"] == 200


def test_playlists_need_some_body():
    rows = {"short": [row(i, 1) for i in range(3)] + [row(9, 1, field="primer amor")], "long": [row(20 + i, 1, form="long") for i in range(3)]}
    assert playlists.missing(rows, {}) == {"encuentros": ["video000000", "video000001", "video000002"], "largos": ["video000020", "video000021", "video000022"]}
    rows["short"][0]["cancelled"] = True
    assert "encuentros" not in playlists.missing(rows, {})
    assert playlists.missing(rows, {"encuentros": {"videos": ["video000001"]}})["encuentros"] == ["video000002"]


def test_every_field_has_a_playlist():
    from src.themes import EMOTIVE_FIELDS
    assert {f for fields in playlists.FIELDS.values() for f in fields} <= set(EMOTIVE_FIELDS)
    assert all(playlists.list_for("short", f) in playlists.LISTS for f in EMOTIVE_FIELDS) and playlists.list_for("short", None) is None


def test_followed_channels_compare_like_with_like(tmp_path):
    videos = [{"id": str(i), "titulo": "t", "vistas": v, "segundos": 40, "fecha": "2027-01-01", "dias": 5} for i, v in enumerate((100, 100, 100, 100, 100, 900))]
    videos += [{"id": "L", "titulo": "t", "vistas": 99999, "segundos": 900, "fecha": "2027-01-01", "dias": 5}]
    assert [(v["id"], v["veces"]) for v in followed.study(videos, NOW)] == [("5", 9.0)]
    assert settings(tmp_path, canales=["@bueno.canal", "malo", 3, "@x y"])["channels"] == ["@bueno.canal"]


def test_week_numbers():
    days = {(NOW - timedelta(days=d)).date().isoformat(): {"youtube": 10, "tiktok": 5, "suscriptores": 100 - d} for d in range(10)}
    found = weekly.numbers(days, {"short": [row(1, 5), row(2, 5, days=9)]}, NOW)
    assert found["visitas"] == 105 and found["visitas_antes"] == 45 and found["suscriptores"] == 7 and found["videos"] == 1


def test_material_is_cut_per_story(tmp_path):
    pytest.importorskip("cryptography")
    import shutil
    import zipfile
    if not shutil.which("ffmpeg"):
        pytest.skip("sin ffmpeg")
    from src.media import ffmpeg
    from src.tts import Word
    ffmpeg("-f", "lavfi", "-i", "sine=d=130", "-ar", 48000, "-ac", 1, tmp_path / "v.wav")
    chapter = {"title": "T", "summary": "s", "paragraphs": ["T.", "Uno", "Dos", "Tres"], "visual_queries": ["a"] * 4}
    ends = [2, 20, 40, 64, 66, 70, 75, 80]  # la segunda es demasiado corta
    words = [Word("Uno", 3, 4), Word("Tres", 41, 42)]
    pack = pieces.cut_material([chapter, chapter], tmp_path / "v.wav", ends, words, 2, tmp_path / "t.zip")
    data = json.loads(zipfile.ZipFile(pack).read("datos.json"))
    assert len(data) == 1 and data[0]["ends"] == [18, 38, 60.4] and data[0]["words"][0] == ["Uno", 1, 2] and len(data[0]["scenes"]) == 3


def test_a_new_playlist_is_given_time():
    from types import SimpleNamespace as N
    answers, waits = [N(status_code=404, text="playlistNotFound"), N(status_code=409, text=""), N(status_code=200, text="")], []
    session = N(post=lambda *a, **k: answers.pop(0))
    assert playlists._add(session, "PL", "v", waits.append).status_code == 200 and waits == [4, 8, 1]


def test_long_videos_try_their_own_titles(tmp_path, monkeypatch):
    done = []
    monkeypatch.setattr(rescue, "FILE", tmp_path / "r.json")
    monkeypatch.setattr(changes, "FOLDER", tmp_path / "c")
    monkeypatch.setattr(rescue.owner, "session", lambda kind: object())
    monkeypatch.setattr(rescue.manage, "on_youtube", lambda s, v, a, t, w: done.append(t))
    long = {**row(1, 6, form="long"), "titulos": ["Primero de los tres", "Segundo de los tres", "Tercero de los tres"], "title": "Primero de los tres"}
    rescue.run(None, {"long": [long]}, True, NOW)
    assert done == ["Segundo de los tres"]
    long["title"] = done[-1]
    rescue.run(None, {"long": [long]}, True, NOW + timedelta(days=1))
    assert len(done) == 1  # aún se está midiendo
    rescue.run(None, {"long": [long]}, True, NOW + timedelta(days=4))
    assert done[-1] == "Tercero de los tres"
    long["title"] = done[-1]
    rescue.run(None, {"long": [long]}, True, NOW + timedelta(days=9))
    long["title"] = done[-1]
    rescue.run(None, {"long": [long]}, True, NOW + timedelta(days=14))
    assert len(done) <= 3
