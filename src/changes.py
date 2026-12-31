"""Cambios hechos desde la app en vídeos ya creados: otro título, otra hora o que no salga.

Cada vídeo tiene su archivo (state/cambios/ID.json) para no chocar con los demás trabajos, y se aplica por encima del historial.
Solo biblioteca estándar: también lo usa la comprobación rápida de los workflows.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FOLDER = Path(__file__).resolve().parent.parent / "state" / "cambios"


def load(folder: Path | None = None) -> dict[str, dict[str, Any]]:
    result = {}
    for path in (folder or FOLDER).glob("*.json"):
        try:
            result[path.stem] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return result


def apply(entries: list[dict[str, Any]], known: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Historial con los cambios puestos. Un vídeo cancelado sigue contando como hecho, pero libera su hora."""
    known = load() if known is None else known
    if not known:
        return entries
    result = []
    for e in entries:
        first = known.get(e.get("video_hash") or "") or {}
        name = e.get("youtube_id") or first.get("youtube_id") or ""  # los que esperaron en la cola reciben su identificador después
        change = {**first, **(known.get(name) or {}), "plan": {**first.get("plan", {}), **(known.get(name) or {}).get("plan", {})}}
        if len(change) > 1 or change["plan"]:
            e = {**e, **{k: change[k] for k in ("title", "cancelled", "deleted", "youtube_id") if k in change}, "plan": {**(e.get("plan") or {}), **change.get("plan", {})}}
            e["plan"] = {n: t for n, t in e["plan"].items() if n not in change.get("off", [])}
        result.append(e)
    return result


def save(video: str, change: dict[str, Any], folder: Path | None = None) -> None:
    folder = folder or FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{video}.json").write_text(json.dumps(change, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
