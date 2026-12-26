"""Contabilidad local de la cuota de YouTube Data API v3.

Desde junio de 2026 hay contadores separados: búsquedas (search.list), subidas
(videos.insert) y el resto ("general"). Se reinician a medianoche del Pacífico.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .state_store import write_json

log = logging.getLogger("quota")

COSTS = {  # método -> (contador, coste)
    "search.list": ("search", 1),
    "videos.insert": ("upload", 1),
    "videos.list": ("general", 1),
    "channels.list": ("general", 1),
    "playlistItems.list": ("general", 1),
    "thumbnails.set": ("general", 50),
}


class QuotaExceeded(RuntimeError):
    """No queda margen de cuota para continuar."""


class QuotaTracker:
    def __init__(self, path: str | Path, limits: dict[str, int]):
        self.path, self.limits = Path(path), limits
        self.today = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        self.used = {b: 0 for b in limits}
        if data.get("date") == self.today:
            self.used.update(data.get("used", {}))

    def can_afford(self, *methods: str) -> bool:
        need: dict[str, int] = {}
        for method in methods:
            bucket, cost = COSTS[method]
            need[bucket] = need.get(bucket, 0) + cost
        return all(self.used[b] + n <= self.limits[b] for b, n in need.items())

    def charge(self, method: str) -> None:
        """Se llama ANTES de cada petición: los intentos fallidos también gastan."""
        bucket, cost = COSTS[method]
        if not self.can_afford(method):
            raise QuotaExceeded(f"Sin cuota para {method}: {self.used[bucket]}/{self.limits[bucket]} en '{bucket}'")
        self.used[bucket] += cost
        write_json(self.path, {"date": self.today, "used": self.used})

    def summary(self) -> str:
        return ", ".join(f"{b} {self.used[b]}/{self.limits[b]}" for b in self.limits)
