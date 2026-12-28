import pytest
from src.manage import ChangeError, delete_on_youtube


class Fake:
    def __init__(self): self.videos, self.deleted = {"abc12345": "Uno", "xyz12345": "Dos"}, []
    def get(self, url, params, timeout):
        self.answer = {"items": [{"id": params["id"], "snippet": {"title": self.videos[params["id"]]}}] if params["id"] in self.videos else []}
        return self
    def delete(self, url, params, timeout): self.deleted.append(params["id"]); del self.videos[params["id"]]; return self
    def raise_for_status(self): pass
    def json(self): return self.answer


def test_only_deletes_when_the_title_matches(monkeypatch):
    monkeypatch.setattr('src.manage.time.sleep', lambda s: None)
    s = Fake()
    for video, title in (("abc12345", "Dos"), ("abc12345", "")):
        with pytest.raises(ChangeError):
            delete_on_youtube(s, video, title)
    delete_on_youtube(s, "nada1234", "Uno")
    assert s.deleted == []
    delete_on_youtube(s, "abc12345", "Uno")
    assert s.deleted == ["abc12345"] and list(s.videos) == ["xyz12345"]


def test_publish_now():
    from src.manage import youtube_body
    now = {"id": "a", "status": {"privacyStatus": "private", "publishAt": "2026-12-29T08:10:00Z", "license": "youtube"}}
    assert youtube_body(now, "ya", "", "x")[1]["status"] == {"privacyStatus": "public", "license": "youtube"}
    assert youtube_body(now, "cancelar", "", "")[1]["status"]["privacyStatus"] == "private"
