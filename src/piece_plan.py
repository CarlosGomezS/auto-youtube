"""Cuántos trozos tocan hoy y a qué hora salen. Solo biblioteca estándar: también lo usa la comprobación rápida del workflow."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import settings as S

FOLDER = S.ROOT / "state" / "trozos"  # un archivo por largo: así dos trabajos a la vez no chocan
APART = 75  # minutos entre un trozo y cualquier otro vídeo de esa red


def load(folder: Path | None = None) -> list[dict[str, Any]]:
    """Todos los trozos; los hechos, por orden de fecha."""
    items: list[dict[str, Any]] = []
    for path in sorted((folder or FOLDER).glob("*.json")):
        try:
            items += json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return sorted(items, key=lambda i: i.get("date", ""))


def save(items: list[dict[str, Any]], long: str, folder: Path | None = None) -> None:
    folder = folder or FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    mine = sorted((i for i in items if i["long"] == long), key=lambda i: i["n"])
    (folder / f"{long}.json").write_text(json.dumps(mine, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def as_entries(items: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Los trozos hechos, con la forma del historial. Cuentan como extra: no quitan sitio a los cortos."""
    return [{"status": "uploaded", "youtube_id": None, "video_hash": f"trozo-{i['id']}", "date": i["date"], "title": i["title"], "field": i["field"],
             "sound": i["sound"], "style": None, "theme": "emotivo", "plan": i["plan"], "posts": i["posts"], "text": i.get("text", ""), "order": "trozo", "piece": i["long"]}
            for i in (load() if items is None else items) if i["status"] == "uploaded"]


def _local(text: str) -> datetime:
    from .planner import LOCAL
    return datetime.fromisoformat(text).astimezone(LOCAL)


def wanted_today(items: list[dict[str, Any]], settings: dict[str, Any], now: datetime) -> list[str]:
    """Redes a las que hoy les falta algún trozo."""
    from .planner import LOCAL
    if settings["paused"]:
        return []
    today = now.astimezone(LOCAL).date()
    made = {n: sum(i["status"] == "uploaded" and n in i["plan"] and _local(i["date"]).date() == today for i in items) for n in settings["pieces"]}
    return [n for n, c in settings["pieces"].items() if made[n] < c]


def best_moment(items: list[dict[str, Any]], settings: dict[str, Any], networks: list[str], now: datetime) -> dict[str, str]:
    """La mejor hora libre de hoy o mañana en cada red, lejos de los demás vídeos."""
    from . import planner
    entries = planner._entries("short")
    try:
        learned = json.loads(planner.HOURS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        learned = {}
    result = {}
    for network in networks:
        saved = (learned.get("short") or {}).get(network) or {}
        values = {int(h): v["valor"] for h, v in saved.items()} or planner.PRIOR
        taken = [_local(e["plan"][network]) for e in entries if (e.get("plan") or {}).get(network)]
        soon, options = now.astimezone(planner.LOCAL) + timedelta(minutes=25), []
        for ahead in (0, 1):
            day = now.astimezone(planner.LOCAL) + timedelta(days=ahead)
            # Mañana aún no están puestos los cortos: se dejan libres sus horas de costumbre.
            usual = [day.replace(hour=int(h[:2]), minute=int(h[3:]), second=0, microsecond=0) for h in planner.hours_for("short", network, settings, learned)] if ahead else []
            for hour in range(11, 24):
                slot = day.replace(hour=hour, minute=planner.MINUTES[network] + 25, second=0, microsecond=0)
                if slot >= soon and all(abs((slot - t).total_seconds()) >= APART * 60 for t in taken + usual):
                    options.append((values.get(hour, 0) - ahead * .15, slot))
        if options:
            result[network] = max(options)[1].astimezone(timezone.utc).isoformat(timespec="seconds")
    return result


if __name__ == "__main__":
    items, decided = load(), S.load()
    now = datetime.now(timezone.utc)
    answer = any(i["status"] == "pending" for i in items) and (os.environ.get("CUANDO") == "ahora" or bool(wanted_today(items, decided, now)))
    print("Hace falta un trozo:", answer)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"falta={str(answer).lower()}\n")
    sys.exit(0)
