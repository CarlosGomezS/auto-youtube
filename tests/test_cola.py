"""Vídeos que esperan hueco en YouTube."""
import json
from datetime import datetime, timedelta, timezone

from src import changes, planner as P, upload_queue as Q, uploader


def test_queue_uploads_later_and_the_history_learns_its_id(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    later = (now + timedelta(hours=5)).isoformat(timespec="seconds")
    monkeypatch.setattr(Q, "FOLDER", tmp_path / "cola")
    monkeypatch.setattr(changes, "FOLDER", tmp_path / "c")
    (tmp_path / "cola").mkdir()
    monkeypatch.setattr(Q.vault, "save", lambda f, n, k=".mp4": f"u/{n}{k}")
    monkeypatch.setattr(Q.vault, "load", lambda u, t: t)
    gone = []
    monkeypatch.setattr(Q.vault, "remove", gone.append)
    monkeypatch.setattr(uploader, "build_uploader_client", lambda: None)
    body = {"snippet": {"title": "T"}, "status": {"privacyStatus": "public"}}
    Q.add("hashhash", "short", tmp_path / "v.mp4", None, body, later)

    def closed(*a):
        raise uploader.UploadLimit("tope")
    monkeypatch.setattr(uploader, "upload_video", closed)
    assert Q.main() == 0 and len(Q.waiting()) == 1 and not gone
    sent = []
    monkeypatch.setattr(uploader, "upload_video", lambda c, v, b, q, n: sent.append(b["status"]) or "YTYTYTYTYTY")
    assert Q.main() == 0 and Q.waiting() == [] and gone == ["u/cola_hashhash.mp4"] and sent == [{"privacyStatus": "private", "publishAt": later}]
    entry = {"video_hash": "hashhash", "youtube_id": None, "title": "T", "plan": {"youtube": "x", "tiktok": "y"}}
    changes.save("YTYTYTYTYTY", {"title": "Otro"}, tmp_path / "c")
    fixed = changes.apply([entry], changes.load(tmp_path / "c"))[0]
    assert fixed["youtube_id"] == "YTYTYTYTYTY" and fixed["title"] == "Otro" and fixed["plan"] == {"youtube": later, "tiktok": "y"}


def test_a_missed_hour_gets_another(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(P, "_entries", lambda form: [])
    when = Q.moment({"form": "short", "name": "a", "when": (now - timedelta(hours=1)).isoformat()}, now)
    assert datetime.fromisoformat(when) > now
