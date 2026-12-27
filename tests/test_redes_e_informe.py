"""Publicación en otras redes, informe diario y filtro de los trucos."""
import json
import re

import pytest

from src import distributor
from src.config import apply_theme, load_config
from src.report import growth
from src.themes import THEMES, UNSAFE_TRICKS

SCRIPT = {"title": "Un título", "description": "Una \"descripción\" #shorts"}
OPTS = {"enabled": True, "services": ["instagram", "tiktok"], "caption_limit": 2000}


class Reply:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def fake_buffer(monkeypatch, services, message=None, status="sent"):
    monkeypatch.setattr(distributor.time, "sleep", lambda s: None)
    sent = []

    def request(method, url, **kwargs):
        if "uploads" in url:
            sent.append(kwargs["headers"])
            return Reply({"id": "vid1", "status": "ready"})
        query = kwargs["json"]["query"]
        sent.append(query)
        if "post(input" in query:
            return Reply({"data": {"post": {"status": status, "externalLink": "https://x", "error": {"message": "formato"}}}})
        if "createPost" in query:
            return Reply({"data": {"createPost": {"message": message} if message else {"post": {"id": "p"}}}})
        if "channels" in query:
            return Reply({"data": {"channels": [{"id": s, "service": s.split("-")[0], "type": s.split("-")[-1]} for s in services]}})
        return Reply({"data": {"account": {"organizations": [{"id": "org"}]}}})

    monkeypatch.setattr(distributor, "request", request)
    monkeypatch.setenv("BUFFER_API_KEY", "clave-de-prueba")
    return sent


def test_without_key_nothing_is_sent(tmp_path, monkeypatch):
    monkeypatch.delenv("BUFFER_API_KEY", raising=False)
    assert distributor.share_everywhere(tmp_path / "no.mp4", SCRIPT, OPTS) == []


def test_publishes_on_each_connected_network(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"1234")
    sent = fake_buffer(monkeypatch, ["instagram", "tiktok", "facebook"])
    assert distributor.share_everywhere(video, SCRIPT, OPTS) == ["instagram", "tiktok"]
    posts = [q for q in sent if isinstance(q, str) and "createPost" in q]
    assert len(posts) == 2 and "type: reel" in posts[0] and "isAiGenerated: true" in posts[1]
    assert json.dumps(distributor.caption(SCRIPT, 2000), ensure_ascii=False) in posts[0]


def test_a_rejection_never_breaks_the_run(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"1234")
    fake_buffer(monkeypatch, ["tiktok"], message="límite alcanzado")
    assert distributor.share_everywhere(video, SCRIPT, OPTS) == []
    assert distributor.share_everywhere(tmp_path / "falta.mp4", SCRIPT, OPTS) == []


def test_growth_since_last_recorded_day():
    history = {"2026-12-25": {"a": 10}, "2026-12-26": {"a": 40}, "2026-12-27": {"a": 50}}
    assert growth("a", "2026-12-27", 60, history) == 20
    assert growth("b", "2026-12-27", 7, history) == 7


@pytest.mark.parametrize("text,blocked", [("mezcla lejía con agua", True), ("desmonta el enchufe", True),
                                          ("frota con medio limón y procura secar bien", False)])
def test_dangerous_tricks_are_blocked(text, blocked):
    assert bool(re.search(UNSAFE_TRICKS, text, re.I)) is blocked


@pytest.mark.parametrize("form", ["short", "long"])
def test_every_theme_in_the_experiment_is_ready(form, monkeypatch):
    monkeypatch.setenv("VIDEO_FORMAT", form)
    themes = load_config()["experiment"]["themes"]
    for name in themes:
        cfg = load_config()
        apply_theme(cfg, name)
        assert cfg["content"]["keywords"] and THEMES[name].styles and THEMES[name].fields


def test_waits_when_asked_to_slow_down(monkeypatch):
    from types import SimpleNamespace

    from src import media
    replies = [SimpleNamespace(status_code=429, headers={"Retry-After": "40"}, raise_for_status=lambda: None),
               SimpleNamespace(status_code=429, headers={}, raise_for_status=lambda: None),
               SimpleNamespace(status_code=200, headers={}, raise_for_status=lambda: None)]
    waits = []
    monkeypatch.setattr(media.requests, "request", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(media.time, "sleep", waits.append)
    assert media.request("GET", "https://x").status_code == 200 and waits == [40, 50]


def test_rejected_by_the_network_does_not_count(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"1234")
    fake_buffer(monkeypatch, ["tiktok"], status="error")
    assert distributor.share_everywhere(video, SCRIPT, OPTS) == []


def test_personal_instagram_is_skipped(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"1234")
    fake_buffer(monkeypatch, ["instagram-profile", "tiktok-account"])
    assert distributor.ready_services(OPTS) == ["tiktok"]
    assert distributor.share_everywhere(video, SCRIPT, OPTS) == ["tiktok"]


def test_a_batch_stops_when_the_list_or_the_voice_runs_out(monkeypatch):
    from src import replicate
    from src.narrator import NarratorUnavailable
    results = [["tiktok"], [], ["instagram"], None, ["no debería"]]
    monkeypatch.setattr(replicate, "replicate_next", lambda: results.pop(0))
    monkeypatch.setenv("CUANTOS", "9")
    assert replicate.main() == 0 and results == [["no debería"]]

    def no_voice():
        raise NarratorUnavailable("sin cupo")
    monkeypatch.setattr(replicate, "replicate_next", no_voice)
    assert replicate.main() == 1


def test_a_finished_video_is_never_made_twice(tmp_path, monkeypatch):
    from src import replicate
    calls = []
    monkeypatch.setattr(replicate, "PENDING", tmp_path / "r.json")
    monkeypatch.setattr(replicate, "ROOT", tmp_path)
    monkeypatch.setattr(replicate, "ready_services", lambda o: ["instagram", "tiktok"])
    monkeypatch.setattr(replicate.vault, "save", lambda video, name: calls.append("guardar") or "url")
    monkeypatch.setattr(replicate.vault, "load", lambda url, target: calls.append("recuperar") or target)
    monkeypatch.setattr(replicate.vault, "remove", lambda url: calls.append("borrar"))
    monkeypatch.setattr(replicate, "build_video", lambda *a: pytest.fail("no debe volver a montarse"))
    script = {**SCRIPT, "scenes": []}
    replicate.keep_pending(tmp_path / "v.mp4", script, "yt1", ["instagram", "tiktok"], ["instagram", "tiktok"])
    assert calls == []
    replicate.keep_pending(tmp_path / "v.mp4", script, "yt1", ["tiktok"], ["instagram", "tiktok"])
    monkeypatch.setattr(replicate, "share_everywhere", lambda video, s, opts: list(opts["services"]))
    assert replicate.replicate_next() == ["instagram"] and calls == ["guardar", "recuperar", "borrar"]
    assert replicate.replicate_next() is None
