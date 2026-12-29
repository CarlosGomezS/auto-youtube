"""Radiografía del canal: quién lo ve, de dónde llega y en qué se diferencian cortos y largos. Solo lee; no guarda nada.

    python -m src.deep [días]
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from typing import Any

import requests

from . import owner
from .audience import API

ASKS: list[tuple[str, dict[str, Any]]] = [
    ("cortos y largos", {"metrics": "views,estimatedMinutesWatched,averageViewDuration,subscribersGained", "dimensions": "creatorContentType"}),
    ("de dónde llegan", {"metrics": "views,estimatedMinutesWatched", "dimensions": "insightTrafficSourceType", "sort": "-views"}),
    ("de dónde llegan a los largos", {"metrics": "views,estimatedMinutesWatched", "dimensions": "insightTrafficSourceType", "filters": "creatorContentType==videoOnDemand", "sort": "-views"}),
    ("países", {"metrics": "views,averageViewDuration", "dimensions": "country", "sort": "-views", "maxResults": 15}),
    ("edad y sexo", {"metrics": "viewerPercentage", "dimensions": "ageGroup,gender"}),
    ("aparatos", {"metrics": "views,estimatedMinutesWatched", "dimensions": "deviceType", "sort": "-views"}),
    ("suscritos o no", {"metrics": "views,averageViewDuration", "dimensions": "subscribedStatus"}),
    ("por día", {"metrics": "views,subscribersGained,subscribersLost", "dimensions": "day", "sort": "day"}),
    ("vídeos", {"metrics": "views,averageViewDuration,averageViewPercentage,likes,shares,subscribersGained", "dimensions": "video", "sort": "-views", "maxResults": 40}),
    ("búsquedas", {"metrics": "views", "dimensions": "insightTrafficSourceDetail", "filters": "insightTrafficSourceType==YT_SEARCH", "sort": "-views", "maxResults": 20}),
]


def main() -> int:
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 28
    session = owner.session("audiencia")
    if not session:
        print("Falta el permiso de audiencia")
        return 1
    today = date.today()
    for name, ask in ASKS:
        answer = session.get(API, params={"ids": "channel==MINE", "startDate": str(today - timedelta(days=days)), "endDate": str(today), **ask}, timeout=60)
        print(f"\n## {name}")
        if answer.status_code != 200:
            print("sin datos:", " ".join(answer.text.split())[:160])
            continue
        body = answer.json()
        print(" | ".join(h["name"] for h in body.get("columnHeaders", [])))
        for row in body.get("rows") or []:
            print(" | ".join(str(round(v, 1) if isinstance(v, float) else v) for v in row))
    channel = session.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "statistics,status,topicDetails,localizations,contentDetails", "mine": "true"}, timeout=60)
    print("\n## canal\n", channel.text[:1500] if channel.ok else channel.status_code)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except requests.RequestException as exc:
        print("Corte de red:", type(exc).__name__)
        sys.exit(1)
