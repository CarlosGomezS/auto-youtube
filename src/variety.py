"""Variedad real entre vídeos: estilo narrativo, voz y campo temático rotan según el historial."""
from __future__ import annotations


def least_recent(options: list[str], used: list[str | None]) -> str:
    """La opción que lleva más tiempo sin usarse; `used` va de la más antigua a la más reciente."""
    last = {value: position for position, value in enumerate(used)}
    return min(options, key=lambda option: last.get(option, -1))
