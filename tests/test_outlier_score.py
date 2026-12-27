from types import SimpleNamespace

import pytest

from src.outlier_finder import (OutlierFinder, chunks, is_music, looks_like_spam, median_ratio, outlier_score,
                                parse_duration, subs_ratio)
from src.quota import QuotaExceeded, QuotaTracker
from src.state_store import StateStore, normalize_topic


def test_subs_ratio_uses_floor_of_100():
    assert subs_ratio(50_000, 1_000) == 50
    assert subs_ratio(1_000, 3) == 10


def test_median_ratio():
    assert median_ratio(10_000, [100, 1_000, 50_000]) == (1_000, 10)
    assert median_ratio(10_000, [100, 200]) == (None, None)
    assert median_ratio(500, [0, 0, 0]) == (0, 500)


def test_score_is_geometric_mean_with_cap():
    assert outlier_score(25, 4) == 10
    assert outlier_score(25, None) == 5
    assert outlier_score(1_000_000, 1) == outlier_score(1_000, 1) == 31.62
    assert outlier_score(20, 20) > outlier_score(100, 2)  # premia destacar en ambos


@pytest.mark.parametrize("iso,seconds", [("PT59S", 59), ("PT1M5S", 65), ("PT2H", 7200), ("P1DT1S", 86401), ("", 0)])
def test_parse_duration(iso, seconds):
    assert parse_duration(iso) == seconds


def test_spam_and_music():
    assert looks_like_spam("Mira #a #b #c #d #e")
    assert looks_like_spam("😱😱😱 #shorts")
    assert not looks_like_spam("El misterio de Tunguska #shorts")
    assert is_music("10", "x", "y") and is_music("24", "Tema (Official Video)", "y") and is_music("24", "x", "Ana - Topic")
    assert not is_music("27", "Por qué el mar es salado", "Ciencia")


def test_chunks_of_50():
    assert [len(c) for c in chunks([str(i) for i in range(120)])] == [50, 50, 20]


def test_topics_are_not_repeated(tmp_path):
    path = tmp_path / "p.json"
    StateStore(path).add(video_id="abc", source_title="¿Qué pasó en Tunguska?", topic="La explosión de Tunguska en 1908",
                         status="uploaded")
    state = StateStore(path)
    assert state.video_seen("abc") and not state.video_seen("xyz")
    assert state.topic_seen("Explosión de TUNGUSKA, 1908")
    assert state.topic_seen("¿Que paso en tunguska? #shorts")
    assert not state.topic_seen("Por qué el mar es salado")
    assert state.made_today("uploaded") == 1 and state.made_today("dry_run") == 0
    assert "abc" not in path.read_text() and "Qué pasó" not in path.read_text()


def test_normalize_topic():
    assert normalize_topic("¡El MISTERIO de Tunguska! #shorts") == "misterio tunguska"


def test_quota_aborts_and_persists(tmp_path):
    limits = {"search": 2, "upload": 1, "general": 60}
    QuotaTracker(tmp_path / "q.json", limits).charge("search.list")
    quota = QuotaTracker(tmp_path / "q.json", limits)
    quota.charge("search.list")
    with pytest.raises(QuotaExceeded):
        quota.charge("search.list")
    assert quota.can_afford("videos.insert", "thumbnails.set")
    assert not quota.can_afford("videos.insert", "videos.insert")


class FakeYouTube:
    """Simula la API: ch1 tiene un outlier, ch2 es grande y ch3 es una granja de contenido."""

    def __init__(self, recent_iso, old_iso):
        self.recent, self.old, self.calls = recent_iso, old_iso, []

    def __getattr__(self, resource):
        return lambda: SimpleNamespace(list=lambda **kw: SimpleNamespace(
            execute=lambda num_retries=0: self._respond(resource, kw)))

    def _video(self, vid):
        winner = vid.startswith("win")
        return {"id": vid, "snippet": {"title": f"Historia curiosa número {vid}", "channelId": "ch" + vid[-1],
                                       "channelTitle": "Canal", "categoryId": "27",
                                       "publishedAt": self.recent if winner or vid.endswith("3") else self.old[int(vid[3])]},
                "contentDetails": {"duration": "PT50S"}, "statistics": {"viewCount": "100000" if winner else "2000"}}

    def _respond(self, resource, kw):
        self.calls.append((resource, kw))
        if resource == "search":
            return {"items": [{"id": {"videoId": f"win{i}"}} for i in (1, 2, 3)]}
        if resource == "videos":
            return {"items": [self._video(v) for v in kw["id"].split(",")]}
        if resource == "channels":
            subs = {"ch1": "4000", "ch2": "900000", "ch3": "4000"}
            return {"items": [{"id": c, "statistics": {"subscriberCount": subs[c]},
                               "contentDetails": {"relatedPlaylists": {"uploads": "UU" + c}}} for c in kw["id"].split(",")]}
        channel = kw["playlistId"][-1]
        return {"items": [{"contentDetails": {"videoId": v}} for v in ["win" + channel] + [f"old{i}{channel}" for i in range(6)]]}


def test_finder_end_to_end(tmp_path):
    from datetime import datetime, timedelta, timezone

    from src.config import load_config
    cfg = load_config()
    now = datetime.now(timezone.utc)
    iso = lambda days: (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    api = FakeYouTube(iso(5), [iso(20 + i * 3) for i in range(6)])
    quota = QuotaTracker(tmp_path / "q.json", cfg["quota"])
    results = OutlierFinder(cfg, api, quota, StateStore(tmp_path / "p.json")).find()
    assert [r.video_id for r in results] == ["win1"]
    assert (results[0].ratio_subs, results[0].ratio_median) == (25, 50)
    assert results[0].score == pytest.approx(35.36)
    assert quota.used["search"] == len(cfg["content"]["keywords"]) * len(cfg["outliers"]["search_orders"])
