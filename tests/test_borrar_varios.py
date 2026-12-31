from src import manage


def _run(monkeypatch, video, value):
    seen = []
    monkeypatch.setattr(manage, "main", lambda: seen.append((manage.os.environ["VIDEO"], manage.os.environ["VALOR"])) or 0)
    for name, text in (("ACCION", "borrar"), ("VIDEO", video), ("VALOR", value)):
        monkeypatch.setenv(name, text)
    return manage.several(), seen


def test_each_video_keeps_its_own_title(monkeypatch):
    assert _run(monkeypatch, "aaaaaaaaaaa bbbbbbbbbbb", "Uno\nDos") == (0, [("aaaaaaaaaaa", "Uno"), ("bbbbbbbbbbb", "Dos")])


def test_nothing_is_deleted_if_a_title_is_missing(monkeypatch):
    assert _run(monkeypatch, "aaaaaaaaaaa bbbbbbbbbbb", "Uno") == (1, [])
