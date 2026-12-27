"""Detector de outliers: vídeos recientes de canales pequeños que rinden muy por encima de lo normal."""
from __future__ import annotations

import logging
import math
import re
import statistics
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

import requests

from .quota import QuotaTracker
from .state_store import StateStore

log = logging.getLogger("outliers")

MUSIC_CATEGORY = "10"
SHORT_MAX_SECONDS = 180
MUSIC_RE = re.compile(r"\b(official (music )?video|videoclip|lyrics?|letra|karaoke|remix|full album|playlist|mix 20\d\d)\b", re.I)


@dataclass
class Outlier:
    video_id: str
    title: str
    description: str
    tags: list[str]
    channel_id: str
    channel_title: str
    published_at: str
    duration_seconds: int
    views: int
    likes: int
    comments: int
    subscribers: int
    ratio_subs: float
    median_views: float | None
    ratio_median: float | None
    score: float
    transcript: str | None = field(default=None, repr=False)

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "url": self.url}


# ---------- Cálculo puro (cubierto por tests) ----------

def subs_ratio(views: int, subscribers: int) -> float:
    return views / max(subscribers, 100)


def median_ratio(views: int, channel_views: Iterable[int]) -> tuple[float | None, float | None]:
    """(mediana, vistas/mediana). Con menos de 3 vídeos la mediana no es fiable y devuelve None."""
    values = list(channel_views)
    if len(values) < 3:
        return None, None
    median = statistics.median(values)
    return median, views / max(median, 1)


def outlier_score(ratio_subs: float, ratio_median: float | None, cap: float = 1000.0) -> float:
    """Media geométrica de ambos ratios, con tope por ratio.

    Exige que destaquen los dos a la vez: 25x suscriptores y 4x mediana -> 10.
    Sin mediana fiable, ese ratio cuenta como 1 (neutro), lo que penaliza al vídeo.
    """
    second = 1.0 if ratio_median is None else ratio_median
    return round(math.sqrt(min(ratio_subs, cap) * min(second, cap)), 2)


def parse_duration(iso: str) -> int:
    match = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", iso or "")
    if not match:
        return 0
    d, h, m, s = (int(x or 0) for x in match.groups())
    return d * 86400 + h * 3600 + m * 60 + s


def looks_like_spam(title: str, max_hashtags: int = 4) -> bool:
    if len(re.findall(r"#\w+", title)) > max_hashtags:
        return True
    return len(re.findall(r"[^\W\d_]", re.sub(r"#\w+", "", title))) < 8  # solo emojis, símbolos o hashtags


def is_music(category_id: str, title: str, channel: str) -> bool:
    return (category_id == MUSIC_CATEGORY or channel.endswith(" - Topic")
            or "vevo" in channel.lower() or bool(MUSIC_RE.search(title)))


def chunks(items: list[str], size: int = 50) -> Iterable[list[str]]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# ---------- Acceso a datos ----------

class OutlierFinder:
    def __init__(self, cfg: dict[str, Any], youtube: Any, quota: QuotaTracker, state: StateStore):
        self.cfg, self.opts = cfg, cfg["outliers"]
        self.youtube, self.quota, self.state = youtube, quota, state

    def _call(self, method: str, **params: Any) -> dict[str, Any]:
        self.quota.charge(method)
        resource, action = method.split(".")
        return getattr(getattr(self.youtube, resource)(), action)(**params).execute(num_retries=3)

    def _list_by_id(self, method: str, ids: list[str], part: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for batch in chunks(ids):
            items += self._call(method, part=part, id=",".join(batch), maxResults=50).get("items", [])
        return items

    def _search_ids(self, after: datetime, before: datetime) -> list[str]:
        found: dict[str, None] = {}
        for keyword in self.cfg["content"]["keywords"]:
            for order in self.opts["search_orders"]:
                params = dict(part="id", type="video", q=keyword, maxResults=50, order=order,
                              publishedAfter=after.strftime("%Y-%m-%dT%H:%M:%SZ"),
                              publishedBefore=before.strftime("%Y-%m-%dT%H:%M:%SZ"),
                              videoDuration=self.opts["source_duration"])
                if self.opts.get("search_language"):
                    params["relevanceLanguage"] = self.opts["search_language"]
                if self.opts.get("region"):
                    params["regionCode"] = self.opts["region"]
                items = self._call("search.list", **params).get("items", [])
                found.update(dict.fromkeys(i["id"]["videoId"] for i in items))
                log.info("Búsqueda '%s' (%s): %d resultados", keyword, order, len(items))
        return list(found)

    def _rss_ids(self) -> list[str]:
        """Canales vigilados por RSS: no consume cuota. Si falla, se sigue sin ellos."""
        ids: list[str] = []
        ns = {"yt": "http://www.youtube.com/xml/schemas/2015"}
        for channel in self.opts.get("seed_channels") or []:
            try:
                response = requests.get("https://www.youtube.com/feeds/videos.xml",
                                        params={"channel_id": channel}, timeout=15)
                response.raise_for_status()
                ids += [e.text for e in ET.fromstring(response.content).iterfind(".//yt:videoId", ns) if e.text]
            except (requests.RequestException, ET.ParseError) as exc:
                log.warning("RSS del canal %s no disponible: %s", channel, exc)
        return ids

    def _prefilter(self, video: dict[str, Any], after: datetime, before: datetime) -> bool:
        snippet, stats = video["snippet"], video.get("statistics", {})
        return (
            "viewCount" in stats
            and int(stats["viewCount"]) >= self.opts["min_views"]
            and after <= parse_time(snippet["publishedAt"]) <= before
            and snippet.get("liveBroadcastContent", "none") == "none"
            and parse_duration(video["contentDetails"].get("duration", "")) >= self.opts["min_duration_seconds"]
            and not is_music(snippet.get("categoryId", ""), snippet["title"], snippet.get("channelTitle", ""))
            and not looks_like_spam(snippet["title"], self.opts["max_hashtags_in_title"])
            and not self.state.video_seen(video["id"])
            and not self.state.topic_seen(snippet["title"])
        )

    def _channel_baseline(self, playlist_id: str, video: dict[str, Any]) -> tuple[list[int], float]:
        """Vistas de los últimos vídeos del canal (sin el candidato) y ritmo de publicación diario."""
        items = self._call("playlistItems.list", part="contentDetails", playlistId=playlist_id,
                           maxResults=self.opts["channel_history"] + 1).get("items", [])
        ids = [i["contentDetails"]["videoId"] for i in items if i["contentDetails"]["videoId"] != video["id"]]
        recent = self._list_by_id("videos.list", ids[:self.opts["channel_history"]], "snippet,contentDetails,statistics")
        if not recent:
            return [], 0.0
        dates = [parse_time(v["snippet"]["publishedAt"]) for v in recent]
        span_days = max((max(dates) - min(dates)).total_seconds() / 86400, 1.0)

        def views(rows: list[dict[str, Any]]) -> list[int]:
            return [int(v["statistics"]["viewCount"]) for v in rows if "viewCount" in v.get("statistics", {})]

        def short(row: dict[str, Any]) -> bool:
            return parse_duration(row["contentDetails"].get("duration", "")) <= SHORT_MAX_SECONDS

        # Shorts y largos tienen vistas incomparables: se usa el mismo formato si hay muestra suficiente.
        same = views([v for v in recent if short(v) == short(video)])
        return (same if len(same) >= 5 else views(recent)), len(recent) / span_days

    def own_results(self) -> list[dict[str, Any]]:
        """Visitas públicas de los vídeos ya subidos (1 unidad de cuota), para que el editor aprenda."""
        base = self.cfg["content"]["theme"]
        kinds = {e["youtube_id"]: e.get("theme") or base for e in self.state.entries if e.get("youtube_id")}
        ids = list(kinds)[-150:]
        now, rows = datetime.now(timezone.utc), []
        for video in self._list_by_id("videos.list", ids, "snippet,statistics"):
            days = max((now - parse_time(video["snippet"]["publishedAt"])).total_seconds() / 86400, 0.5)
            views = int(video.get("statistics", {}).get("viewCount", 0))
            rows.append({"id": video["id"], "tipo": kinds.get(video["id"], ""), "titulo": video["snippet"]["title"], "vistas": views, "vistas_por_dia": round(views / days),
                         "publicado": video["snippet"]["publishedAt"], "comentarios": int(video.get("statistics", {}).get("commentCount", 0)),
                         "me_gusta": int(video.get("statistics", {}).get("likeCount", 0)), "dias": round(days, 1)})
        return sorted(rows, key=lambda r: r["vistas_por_dia"], reverse=True)

    def find(self) -> list[Outlier]:
        """Candidatos válidos ordenados por Outlier Score; el primero es el ganador del día."""
        now = datetime.now(timezone.utc)
        after = now - timedelta(days=self.opts["max_age_days"])
        before = now - timedelta(days=self.opts["min_age_days"])

        ids = list(dict.fromkeys(self._rss_ids() + self._search_ids(after, before)))
        videos = [v for v in self._list_by_id("videos.list", ids, "snippet,contentDetails,statistics")
                  if self._prefilter(v, after, before)]
        log.info("%d vídeos encontrados, %d tras el primer filtro", len(ids), len(videos))

        channel_ids = list(dict.fromkeys(v["snippet"]["channelId"] for v in videos))
        channels = {c["id"]: c for c in self._list_by_id("channels.list", channel_ids, "statistics,contentDetails")}

        shortlist = []
        for video in videos:
            channel = channels.get(video["snippet"]["channelId"])
            if not channel or channel["statistics"].get("hiddenSubscriberCount"):
                continue
            subs = int(channel["statistics"].get("subscriberCount", 0))
            ratio = subs_ratio(int(video["statistics"]["viewCount"]), subs)
            if self.opts["min_subscribers"] <= subs <= self.opts["max_subscribers"] and ratio >= self.opts["min_subs_ratio"]:
                shortlist.append((ratio, subs, video, channel))
        shortlist.sort(key=lambda row: row[0], reverse=True)
        log.info("%d vídeos de canales pequeños superan %sx suscriptores", len(shortlist), self.opts["min_subs_ratio"])

        results: list[Outlier] = []
        for ratio, subs, video, channel in shortlist[:self.opts["max_channels_analyzed"]]:
            history, per_day = self._channel_baseline(channel["contentDetails"]["relatedPlaylists"]["uploads"], video)
            if per_day > self.opts["max_uploads_per_day"]:
                continue  # granja de contenido
            snippet, stats = video["snippet"], video["statistics"]
            views = int(stats["viewCount"])
            median, ratio_median = median_ratio(views, history)
            if ratio_median is not None and ratio_median < self.opts["min_median_ratio"]:
                continue
            results.append(Outlier(
                video_id=video["id"], title=snippet["title"], description=snippet.get("description", "")[:2000],
                tags=snippet.get("tags", [])[:20], channel_id=snippet["channelId"],
                channel_title=snippet.get("channelTitle", ""), published_at=snippet["publishedAt"],
                duration_seconds=parse_duration(video["contentDetails"]["duration"]), views=views,
                likes=int(stats.get("likeCount", 0)), comments=int(stats.get("commentCount", 0)), subscribers=subs,
                ratio_subs=round(ratio, 2), median_views=median,
                ratio_median=round(ratio_median, 2) if ratio_median is not None else None,
                score=outlier_score(ratio, ratio_median),
            ))
        results.sort(key=lambda o: o.score, reverse=True)
        for o in results[:5]:
            log.info("Score %6.2f | %sx subs | %sx mediana | %s | %s", o.score, o.ratio_subs, o.ratio_median, o.title, o.url)
        return results


def fetch_transcript(video_id: str, languages: list[str]) -> str | None:
    """Opcional: YouTube bloquea a menudo las IP de centros de datos, incluidas las de GitHub Actions."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        available = list(YouTubeTranscriptApi().list(video_id))
        if not available:
            return None
        preferred = next((t for lang in languages for t in available if t.language_code.startswith(lang)), available[0])
        return " ".join(s.text for s in preferred.fetch()).strip() or None
    except Exception as exc:  # la librería lanza muchos tipos distintos y nunca debe parar el proceso
        log.info("Sin transcripción (%s); se continúa con título y descripción", type(exc).__name__)
        return None


def build_youtube_reader(api_key: str) -> Any:
    from googleapiclient.discovery import build
    return build("youtube", "v3", developerKey=api_key, cache_discovery=False)
