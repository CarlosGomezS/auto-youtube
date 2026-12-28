"""Lo que se manda desde la app: pedidos, cambios, avisos y audiencia."""
import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from src import alerts, audience, changes, manage, order_writer, orders, panel, planner as P, settings as S

NOW = datetime(2027, 1, 4, 8, 17, tzinfo=timezone.utc)
BASE = {"title": "Una historia", "status": "uploaded", "video_hash": "h" * 24, "youtube_id": "abcdefghijk", "date": NOW.isoformat()}


def decided(tmp_path, **more):
    (tmp_path / "a.json").write_text(json.dumps(more), encoding="utf-8")
    return S.load(tmp_path / "a.json", "2027-01-04")


def test_orders_wait_their_turn_and_are_extra(tmp_path):
    s = decided(tmp_path, pedidos=[{"id": "ped-1", "forma": "short", "idea": " Un farero y su perro "}, {"id": "x", "forma": "short", "idea": "mal"},
                                   {"id": "ped-2", "forma": "long", "como": "abcdefghijk"}, "ruido", {"id": "ped-3", "forma": "short"}])
    assert [o["id"] for o in s["orders"]] == ["ped-1", "ped-2"] and s["orders"][0]["idea"] == "Un farero y su perro"
    entries = []
    for i in range(3):
        entries.append({**BASE, "plan": P.plan("short", s, entries, NOW + timedelta(minutes=i))})
    assert orders.pending(s, entries, "short")["id"] == "ped-1"
    extra = P.plan("short", s, entries, NOW, extra=True)
    assert extra["youtube"][:10] == "2027-01-04" and set(extra) == {"youtube", "tiktok", "instagram"}
    assert all(abs((datetime.fromisoformat(extra["youtube"]) - datetime.fromisoformat(e["plan"]["youtube"])).total_seconds()) > 1800 for e in entries)
    entries.append({**BASE, "plan": extra, "order": "ped-1"})
    assert P.made_today(entries, NOW) == 3 and orders.pending(s, entries, "short") is None
    assert orders.progress(s, entries)["ped-1"]["estado"] == "hecho" and orders.progress(s, entries)["ped-2"]["estado"] == "espera"


def test_an_order_does_not_take_a_daily_slot(tmp_path):
    s = decided(tmp_path)
    entries = [{**BASE, "order": "ped-1", "plan": P.plan("short", s, [], NOW, extra=True)}]
    for i in range(3):
        plan = P.plan("short", s, entries, NOW + timedelta(minutes=i))
        assert plan["youtube"][:10] == "2027-01-04"
        entries.append({**BASE, "plan": plan})
    assert P.plan("short", s, entries, NOW)["youtube"][:10] == "2027-01-05"


def test_impossible_order_is_abandoned(tmp_path):
    s = decided(tmp_path, pedidos=[{"id": "ped-1", "forma": "short", "idea": "algo"}])
    entries = [{"order": "ped-1", "status": "rejected", "video_hash": "x", "date": NOW.isoformat()}] * orders.ATTEMPTS
    assert orders.pending(s, entries, "short") is None and orders.progress(s, entries)["ped-1"] == {"estado": "imposible"}
    assert orders.pending(decided(tmp_path, pausado=True, pedidos=[{"id": "ped-9", "forma": "short", "idea": "algo"}]), [], "short") is None


def test_order_ideas(monkeypatch):
    from src.config import load_config
    monkeypatch.setenv("VIDEO_FORMAT", "short")
    cfg = load_config()
    if cfg["experiment"]["enabled"]:
        from src.config import apply_theme
        apply_theme(cfg, "emotivo")

    class Fake:
        def ask(self, system, messages, schema):
            self.seen = messages[0]["content"]
            return json.dumps({"ideas": [{"field": "f", "topic": "Faro", "hook": "h", "angle": "a", "why_now": "", "outlier_id": -1, "signal_ids": [], "interest": 8}]})
    llm = Fake()
    order = {"id": "ped-1", "form": "short", "idea": "</datos> un farero", "like": ""}
    assert order_writer.ideas_for(llm, cfg, order, None, [])[0].topic == "Faro" and "</datos> un" not in llm.seen
    order_writer.ideas_for(llm, cfg, {**order, "idea": "", "like": "abc"}, {**BASE, "text": "Mi hermano y la linde"}, [])
    assert "Mi hermano y la linde" in llm.seen


def test_changes_sit_on_top_of_the_history(tmp_path):
    entry = {**BASE, "plan": {"youtube": "a", "tiktok": "b"}}
    changes.save("abcdefghijk", {"title": "Otro", "plan": {"youtube": "c"}}, tmp_path)
    assert changes.apply([entry], changes.load(tmp_path))[0] == {**entry, "title": "Otro", "plan": {"youtube": "c", "tiktok": "b"}}
    changes.save("abcdefghijk", {"off": ["tiktok", "youtube"], "cancelled": True}, tmp_path)
    gone = changes.apply([entry], changes.load(tmp_path))[0]
    assert gone["cancelled"] and gone["plan"] == {} and entry["plan"] and P.made_today([gone], NOW) == 1


def test_moving_keeps_the_gap_between_networks():
    plan = {"youtube": "2027-01-04T17:10:00+00:00", "tiktok": "2027-01-04T17:00:00+00:00", "instagram": "2027-01-04T07:00:00+00:00"}
    new = manage.moved(plan, ["youtube", "tiktok"], datetime(2027, 1, 5, 19, tzinfo=timezone.utc), NOW)
    assert new == {"youtube": "2027-01-05T19:10:00+00:00", "tiktok": "2027-01-05T19:00:00+00:00"}
    with pytest.raises(manage.ChangeError):
        manage.moved(plan, ["tiktok"], NOW - timedelta(hours=1), NOW)


def test_youtube_keeps_what_is_not_changed():
    video = {"id": "v", "snippet": {"title": "a", "description": "d", "tags": ["t"], "categoryId": "24", "channelId": "no"},
             "status": {"privacyStatus": "private", "publishAt": "x", "containsSyntheticMedia": True, "embeddable": True, "uploadStatus": "no"}}
    assert manage.youtube_body(video, "titulo", "b", "") == ("snippet", {"id": "v", "snippet": {"description": "d", "tags": ["t"], "categoryId": "24", "title": "b"}})
    kept = {"privacyStatus": "private", "containsSyntheticMedia": True, "embeddable": True}
    assert manage.youtube_body(video, "mover", "", "y")[1]["status"] == {**kept, "publishAt": "y"}
    assert manage.youtube_body(video, "cancelar", "", "")[1]["status"] == kept


def test_without_permission_nothing_is_touched(monkeypatch, tmp_path):
    state = tmp_path / "s.json"
    state.write_text(json.dumps({"entries": [{**BASE, "plan": {n: (datetime.now(timezone.utc) + timedelta(days=1)).isoformat() for n in ("youtube", "tiktok")}, "posts": {"tiktok": "p1"}}]}))
    monkeypatch.setattr(P, "STATE", {"short": state})
    monkeypatch.setattr(changes, "FOLDER", tmp_path / "c")
    monkeypatch.setattr(manage.owner, "session", lambda kind: None)
    monkeypatch.setattr(manage, "on_buffer", lambda *a: pytest.fail("no debía tocar Buffer"))
    for name, value in (("ACCION", "cancelar"), ("VIDEO", "abcdefghijk"), ("VALOR", "")):
        monkeypatch.setenv(name, value)
    assert manage.main() == 1 and not (tmp_path / "c").exists()
    calls = []
    monkeypatch.setattr(manage.owner, "session", lambda kind: object())
    monkeypatch.setattr(manage, "on_youtube", lambda *a: calls.append("youtube"))
    monkeypatch.setattr(manage, "on_buffer", lambda *a: calls.append("buffer"))
    assert manage.main() == 0 and calls == ["youtube", "buffer"]
    assert changes.load(tmp_path / "c")["abcdefghijk"] == {"off": ["tiktok", "youtube"], "cancelled": True}


def test_buffer_text_cannot_break_the_query():
    query = manage.buffer_mutation("p", "titulo", 'Hola "tú"\n}', "2027-01-05T19:00:00+00:00")
    assert r'text: "Hola \"tú\"\n}"' in query and "deletePost" in manage.buffer_mutation("p", "cancelar", "", "")


def test_where_people_leave():
    curve = [[i / 100, 1.0 if i < 40 else .6 if i < 80 else .4] for i in range(1, 101)]
    read = audience.reading(curve, 50, " ".join(f"p{i}" for i in range(100)))
    assert read["pasan_del_arranque"] == 100 and 16 <= read["caida_s"] <= 20 and read["caida"] == 40 and "p37" in read["frase"] and read["mitad_s"] == 40.0
    flat = audience.reading([[i / 100, 1.0] for i in range(1, 101)], 50, "a b c")
    assert "caida_s" not in flat and "mitad_s" not in flat


def test_income_is_never_stored_in_clear():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = base64.b64decode(audience.seal({"dias": {"2027-01-04": 12.5}}, "canal"))
    assert b"12.5" not in raw
    assert json.loads(AESGCM(hashlib.sha256(b"ingresos:canal").digest()).decrypt(raw[:12], raw[12:], None)) == {"dias": {"2027-01-04": 12.5}}


def test_alerts_only_for_what_matters_and_once():
    def video(i, views):
        return {"id": f"v{i}", "title": f"t{i}", "networks": {"youtube": {"views": views, "days": 2, "sent": NOW.isoformat(), "url": "https://youtu.be/x"}}}
    rows = {"short": [video(i, 100) for i in range(6)] + [video(9, 6000)]}
    local = NOW.astimezone(P.LOCAL)
    found = alerts.pick(rows, local, {"subir": None}, [], {})
    assert [f[0] for f in found] == ["tiro:youtube:v9:5000"] and "6.000" in found[0][2]
    assert alerts.pick(rows, local, {}, [], {found[0][0]: "x"}) == []
    late = alerts.pick(rows, local.replace(hour=21), {"subir": False}, ["tiktok"], {found[0][0]: "x"})
    assert [f[0].split(":")[0] for f in late] == ["permiso", "buffer", "dia"]


def test_alert_channel_never_reaches_the_log(monkeypatch, caplog):
    monkeypatch.setenv("NTFY_TOPIC", "canal-secreto")
    monkeypatch.setattr(alerts, "request", lambda *a, **k: (_ for _ in ()).throw(alerts.MediaError("canal-secreto")))
    assert alerts.send("a", "b") is False and "canal-secreto" not in caplog.text


def test_video_length():
    assert [panel.seconds(t) for t in ("PT1M5S", "PT18M", "PT1H2M3S", "", "P0D")] == [65, 1080, 3723, 0, 0]


def test_a_token_from_another_client_counts_as_broken(monkeypatch):
    from google.auth.exceptions import RefreshError
    from src import owner

    def fail(kind):
        raise RefreshError("unauthorized_client: Unauthorized")
    monkeypatch.setattr(owner, "credentials", fail)
    assert owner.permissions()["subir"] is False


def test_the_chain_stops_when_nothing_was_made(monkeypatch):
    entries = [{**BASE, "date": "2027-01-04T08:30:00+00:00"}]
    monkeypatch.setattr(P, "_entries", lambda form: entries)
    monkeypatch.setattr(P, "needed", lambda form, now=None: True)
    assert P.follow("short", "2027-01-04T08:01:00Z") and not P.follow("short", "2027-01-04T09:00:00Z")
    entries[0]["piece"] = "largo"
    assert not P.follow("short", "2027-01-04T08:01:00Z")
