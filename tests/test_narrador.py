"""El narrador expresivo: emparejar audio y guion, cambiar de modelo y voz de reserva."""
import pytest

from src import narrator as N

OPTS = {"voice": "v", "models": ["a", "b"], "style": "s", "whisper": "base", "min_match": 0.8, "wait_seconds": 21}


def test_align_uses_heard_times_and_fills_gaps():
    heard = [("Mi", 0.0, .2), ("padre", .2, .6), ("volbió", .6, 1.0), ("tarde.", 1.0, 1.4), ("La", 2.0, 2.2), ("luz", 2.2, 2.6)]
    words, ends, matched = N.align(["Mi padre volvió tarde.", "La luz —"], heard, 3.0)
    assert [w for w, _, _ in words] == ["Mi", "padre", "volvió", "tarde.", "La", "luz"]
    assert words[2][1:] == (.6, 1.0) and ends == [pytest.approx(1.88), 3.0] and matched == pytest.approx(5 / 6)


@pytest.fixture
def telling(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(N, "ffmpeg", lambda *a: None)
    monkeypatch.setattr(N, "duration", lambda p: 2.0)
    (tmp_path / "state").mkdir()
    monkeypatch.setattr(N, "ROOT", tmp_path)
    monkeypatch.setattr(N.Narrator, "_listen", lambda self, audio: [("Hola", 0, 1), ("mundo", 1, 2)])
    return N.Narrator(OPTS, sleep=lambda s: None), tmp_path / "t.wav"


def test_daily_quota_moves_to_next_model(telling, monkeypatch):
    teller, target = telling
    used = []

    def speak(self, model, text):
        used.append((model, text))
        if model == "a":
            raise N._Rejected(429, "limit: 10 requests per day")
        return b"x"
    monkeypatch.setattr(N.Narrator, "_speak", speak)
    assert teller.tell(["Hola", "mundo"], ["long", "long"], target).ends[-1] == 2.0
    assert used == [("a", "Hola <long pause> mundo"), ("b", "Hola <long pause> mundo")]


def test_without_quota_the_backup_voice_is_requested(telling, monkeypatch):
    teller, target = telling

    def speak(self, model, text):
        raise N._Rejected(503, "saturado")
    monkeypatch.setattr(N.Narrator, "_speak", speak)
    with pytest.raises(N.NarratorUnavailable):
        teller.tell(["Hola"], [""], target)


def test_without_recognition_times_are_shared_out(telling, monkeypatch):
    teller, target = telling
    monkeypatch.setattr(N.Narrator, "_speak", lambda self, model, text: b"x")

    def broken(self, audio):
        raise TypeError("versión incompatible")
    monkeypatch.setattr(N.Narrator, "_listen", broken)
    take = teller.tell(["Hola", "mundo"], ["", ""], target)
    assert take.words == [("Hola", 0.0, 1.0), ("mundo", 1.0, 2.0)] and take.ends[-1] == 2.0
