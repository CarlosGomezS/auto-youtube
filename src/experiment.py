"""Prueba varios tipos de vídeo y, cuando hay datos, dedica la mayoría de publicaciones al que mejor va."""
from __future__ import annotations

import logging
import random
import statistics
from typing import Any

log = logging.getLogger("experimento")


def summarize_themes(themes: list[str], results: list[dict[str, Any]], min_days: float) -> dict[str, dict[str, float]]:
    """Por tipo: vídeos publicados, vídeos con edad suficiente para juzgarlos y mediana de sus vistas.

    Se usa la mediana y no la media para que un solo golpe de suerte no decida.
    """
    table = {}
    for theme in themes:
        own = [r for r in results if r.get("tipo") == theme]
        mature = [r["vistas"] for r in own if r["dias"] >= min_days]
        table[theme] = {"publicados": len(own), "maduros": len(mature), "mediana": statistics.median(mature) if mature else 0}
    return table


def choose_theme(opts: dict[str, Any], results: list[dict[str, Any]], recent: list[str | None],
                 rng: random.Random | None = None) -> tuple[str, str]:
    """(tipo, motivo). Primero reparte por igual; después, el mejor se lleva casi todo y el resto sigue a prueba."""
    rng, themes = rng or random.Random(), list(opts["themes"])
    table = summarize_themes(themes, results, opts["min_days"])
    last = {theme: position for position, theme in enumerate(recent)}

    def turn(options: list[str]) -> str:  # al que menos se ha publicado y, a igualdad, el que más espera
        return min(options, key=lambda t: (sum(r == t for r in recent), last.get(t, -1)))

    if any(row["maduros"] < opts["min_videos"] for row in table.values()):
        return turn(themes), "fase de prueba: se reparten por igual"
    best = max(themes, key=lambda t: table[t]["mediana"])
    others = [t for t in themes if t != best]
    if others and rng.random() < opts["explore"]:
        return turn(others), f"se sigue probando, aunque el mejor es '{best}'"
    return best, f"es el que mejor va: mediana de {table[best]['mediana']:.0f} vistas"


def report(opts: dict[str, Any], results: list[dict[str, Any]]) -> list[str]:
    table = summarize_themes(opts["themes"], results, opts["min_days"])
    rows = [f"| {theme} | {row['publicados']} | {row['maduros']} | {row['mediana']:.0f} |" for theme, row in
            sorted(table.items(), key=lambda item: -item[1]["mediana"])]
    return ["", "| Tipo | Publicados | Con datos | Mediana de vistas |", "|---|---|---|---|", *rows, ""]
