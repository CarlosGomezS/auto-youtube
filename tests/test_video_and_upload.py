import logging

import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

from src.logging_utils import RedactingFormatter
from src.subtitles import group_words
from src.tts import Word, estimate_words, restore_punctuation, words_from_characters
from src.uploader import UploadError, build_body, build_uploader_client, explain_refresh_error, resumable_upload
from src.video_builder import plan_shots


def test_shots_cover_exactly_the_video():
    shots = plan_shots([3.33, 9.01, 12.5], 12.9, 3.5, 30)
    assert sum(frames for _, frames in shots) == 387
    assert max(frames for _, frames in shots) <= 106
    assert {scene for scene, _ in shots} == {0, 1, 2}


def test_word_timing():
    words = estimate_words("Hola, mundo cruel.", 3)
    assert words[0].start == 0 and words[-1].end == pytest.approx(3)
    assert [w.text for w in restore_punctuation("¿Hola, mundo?", [Word("Hola", 0, 1), Word("mundo", 1, 2)])] == ["¿Hola,", "mundo?"]
    align = {"characters": list("ab c"), "character_start_times_seconds": [0, 1, 2, 3], "character_end_times_seconds": [1, 2, 3, 4]}
    assert words_from_characters(align) == [Word("ab", 0, 2), Word("c", 3, 4)]


def test_subtitle_groups():
    words = [Word(t, i, i + 1) for i, t in enumerate("Uno dos tres cuatro. Cinco".split())]
    assert [[w.text for w in g] for g in group_words(words, 3, 18)] == [["Uno", "dos", "tres"], ["cuatro."], ["Cinco"]]


class FakeRequest:
    def __init__(self, *steps):
        self.steps = list(steps)

    def next_chunk(self):
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return None, step


def http_error(status, reason=""):
    return HttpError(Response({"status": status}), f'{{"error":{{"errors":[{{"reason":"{reason}"}}]}}}}'.encode())


def test_upload_retries_with_growing_backoff():
    waits = []
    request = FakeRequest(http_error(503), ConnectionResetError(), {"id": "nuevo"})
    assert resumable_upload(request, sleep=waits.append)["id"] == "nuevo"
    assert waits[1] > waits[0] >= 2


def test_upload_does_not_retry_permanent_errors():
    with pytest.raises(UploadError, match="quotaExceeded"):
        resumable_upload(FakeRequest(http_error(403, "quotaExceeded")), sleep=lambda s: pytest.fail("no debe esperar"))


def test_body_always_sets_privacy(monkeypatch):
    monkeypatch.setenv("PRIVACY_STATUS", "private")
    from src.config import load_config
    script = {"title": "Hola", "description": "Texto", "tags": ["a"]}
    body = build_body(script, {**load_config()["upload"], "include_stock_credits": True}, ["Ana (https://pexels.com/1)"])
    assert body["status"]["privacyStatus"] == "private" and "Ana" in body["snippet"]["description"]


def test_logs_never_contain_keys(monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY", "clave-super-secreta")
    text = "fallo en https://x.com/v3?key=AIzaABC&q=1 con clave-super-secreta y Bearer abc.def"
    out = RedactingFormatter("%(message)s").format(logging.LogRecord("x", 20, "", 0, text, (), None))
    assert not any(s in out for s in ("AIzaABC", "clave-super-secreta", "abc.def")) and "q=1" in out


@pytest.mark.parametrize("event,dry_run,status,skips", [
    ("schedule", False, "uploaded", True), ("schedule", True, "dry_run", True),
    ("schedule", False, "dry_run", False), ("workflow_dispatch", True, "dry_run", False),
    ("workflow_dispatch", False, "uploaded", False),
])
def test_only_one_video_per_day(monkeypatch, tmp_path, event, dry_run, status, skips):
    from src import main
    from src.config import load_config
    cfg = load_config()
    cfg["dry_run"] = dry_run
    cfg["state"].update(processed_file=str(tmp_path / "p.json"), quota_file=str(tmp_path / "q.json"))
    cfg["upload"]["max_per_day"] = 1
    main.StateStore(tmp_path / "p.json").add(video_id="a", source_title="b", topic="c", status=status)
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.setattr("src.uploader.build_uploader_client", lambda: None)
    if skips:
        assert main.run(cfg, tmp_path) == 0
    else:  # sigue adelante y se detiene al pedir la primera clave
        with pytest.raises(ValueError, match="YOUTUBE_API_KEY"):
            main.run(cfg, tmp_path)


def test_credential_errors_name_the_wrong_secret(monkeypatch):
    assert "CLIENT_ID" in explain_refresh_error("invalid_client: The OAuth client was not found.")
    assert "CLIENT_SECRET" in explain_refresh_error("invalid_client: Unauthorized")
    assert "REFRESH_TOKEN" in explain_refresh_error("unauthorized_client: Unauthorized")
    assert "REFRESH_TOKEN" in explain_refresh_error("invalid_grant: Bad Request")
    for name in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
        monkeypatch.setenv(name, "algo-mal-pegado")
    with pytest.raises(UploadError, match="googleusercontent"):
        build_uploader_client()
