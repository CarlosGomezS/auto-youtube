import requests

from src import notifier

SCRIPT = {"title": "Título", "description": "Texto", "tags": ["a", "b"]}


def test_telegram(monkeypatch, tmp_path):
    video, calls = tmp_path / "v.mp4", []
    video.write_bytes(b"x" * 10)
    monkeypatch.setattr(notifier, "request", lambda method, url, **kw: calls.append((url, kw)))
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert not notifier.send_to_telegram(video, SCRIPT, "ok") and not calls
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "9")
    assert notifier.send_to_telegram(video, SCRIPT, "ok")
    assert [u.rsplit("/", 1)[1] for u, _ in calls] == ["sendVideo", "sendMessage"]
    monkeypatch.setattr(notifier, "MAX_BYTES", 1)
    assert notifier.send_to_telegram(video, SCRIPT, "ok") and calls[2][0].endswith("sendMessage")

    def fail(*args, **kw):
        raise requests.ConnectionError("sin red")
    monkeypatch.setattr(notifier, "request", fail)
    assert not notifier.send_to_telegram(video, SCRIPT, "ok")  # no rompe la ejecución
