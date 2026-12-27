"""Memoria común de Shorts y largos: ninguna historia se repite y los mundos van rotando."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from .learning import effects
from .state_store import StateStore

FAMILY = re.compile(r"\b(madres?|padres?|mam[aá]|pap[aá]|abuel\w*|hij[oa]s?|niet[oa]s?|herman[oa]s?)\b", re.I)
SKETCH = 60
SAME_STORY = 0.24  # medido con guiones reales: las repetidas dan 0,28 o más; las distintas, 0,18 como mucho


def sketch(text: str) -> list[str]:
    """Muestra fija de las palabras largas del texto: basta para reconocer la misma historia con otras frases."""
    words = {w for w in re.findall(r"[a-záéíóúüñ]{6,}", text.lower())}
    return sorted(words, key=lambda w: hashlib.md5(w.encode()).hexdigest())[:SKETCH]


def overlap(a: list[str], b: list[str]) -> float:
    return len(set(a) & set(b)) / max(min(len(a), len(b)), 1)


class StoryMemory:
    def __init__(self, paths: list[Path], similarity: float = SAME_STORY):
        entries = [e for p in paths for e in StateStore(p).entries if e["status"] != "rejected"]
        self.entries = sorted(entries, key=lambda e: e["date"])
        self.similarity = similarity

    def told(self) -> list[dict[str, Any]]:
        """Cada historia por separado; las de los vídeos largos, una a una."""
        rows = []
        for e in self.entries:
            rows += e.get("stories") or ([{"title": e["title"], "plot": e.get("twist", ""), "sketch": e.get("sketch", [])}]
                                         if e.get("title") else [])
        return rows

    def summaries(self, limit: int = 80) -> list[dict[str, str]]:
        return [{"titulo": s["title"], "giro": s["plot"][:220]} for s in self.told()[-limit:]]

    def repeats(self, text: str) -> str:
        """Título de la historia ya contada a la que se parece demasiado, o ''."""
        mine = sketch(text)
        return next((s["title"] for s in self.told() if s.get("sketch") and overlap(mine, s["sketch"]) > self.similarity), "")

    def fields(self, options: list[str], family: list[str], count: int = 8,
               learned: list[dict[str, Any]] | None = None) -> list[str]:
        """Los mundos que llevan más tiempo sin salir. La familia, como mucho uno de cada cinco vídeos."""
        recent = [e.get("field") or "" for e in self.entries]
        last = {name: max((i for i, f in enumerate(recent) if f == name), default=-1) for name in options}
        rested = not any(f in family or FAMILY.search(f"{e.get('title')} {e.get('twist')}")
                         for f, e in list(zip(recent, self.entries))[-4:])
        allowed = [f for f in options if rested or f not in family]
        rested_first = sorted(allowed, key=lambda f: (last[f], hashlib.md5(f"{f}{len(recent)}".encode()).hexdigest()))
        # Con datos: tres mundos que gustan por encima de lo normal (si no son los de los dos últimos vídeos) y el resto, por turno.
        liked = sorted(((a, f) for f, (a, n) in effects(learned or [], "field").items()
                        if a > 0.15 and n >= 2 and f in allowed and f not in recent[-2:]), reverse=True)[:3]
        best = [f for _, f in liked]
        return (best + [f for f in rested_first if f not in best])[:count]
