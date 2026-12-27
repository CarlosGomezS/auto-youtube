"""Señales de actualidad gratuitas: tendencias de búsqueda de Google y titulares por RSS."""
from __future__ import annotations

import html
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

import requests

from .media import request

log = logging.getLogger("actualidad")


@dataclass(frozen=True)
class Signal:
    kind: str  # tendencia | noticia
    title: str
    details: str
    volume: str = ""


def _name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _text(element: ET.Element, name: str) -> str:
    value = next((e.text or "" for e in element if _name(e) == name), "")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(value))).strip()


def parse_trends(xml: bytes) -> list[Signal]:
    signals = []
    for item in ET.fromstring(xml).iter("item"):
        news = [f"{_text(n, 'news_item_title')} ({_text(n, 'news_item_source')})" for n in item if _name(n) == "news_item"]
        signals.append(Signal("tendencia", _text(item, "title"), " | ".join(news)[:600], _text(item, "approx_traffic")))
    return [s for s in signals if s.title]


def parse_news(xml: bytes, limit: int) -> list[Signal]:
    items = list(ET.fromstring(xml).iter("item"))[:limit]
    return [Signal("noticia", _text(i, "title"), _text(i, "description")[:250]) for i in items if _text(i, "title")]


def fetch_signals(opts: dict[str, Any]) -> list[Signal]:
    """Reúne las señales. Una fuente caída se salta: nunca detiene la ejecución."""
    if not opts["enabled"]:
        return []
    sources = [("tendencias", f"https://trends.google.com/trending/rss?geo={opts['geo']}")]
    sources += [("noticias", url) for url in opts["news_feeds"]]
    signals: dict[str, Signal] = {}
    for kind, url in sources:
        try:
            body = request("GET", url, attempts=2, timeout=20, headers={"User-Agent": "Mozilla/5.0 (auto-youtube)"}).content
            found = parse_trends(body) if kind == "tendencias" else parse_news(body, opts["max_news_per_feed"])
        except (requests.RequestException, ET.ParseError) as exc:
            log.warning("Fuente no disponible (%s): %s", url, exc)
            continue
        log.info("%d señales de %s", len(found), url.split("/")[2])
        signals.update({s.title.lower(): s for s in found if s.title.lower() not in signals})
    return list(signals.values())
