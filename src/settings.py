"""Lo que Carlos decide desde el panel (ajustes.json): cuántos vídeos al día en cada red y a qué horas. Solo biblioteca estándar."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "ajustes.json"
KINDS = {"short": "shorts", "long": "largos"}
NETWORKS = {"short": ("youtube", "tiktok", "instagram"), "long": ("youtube",)}
LIMITS = {"short": 6, "long": 3}  # el cupo de voz gratuito no da para más
DEFAULTS = {"short": 3, "long": 2}


def _number(value: Any, default: int, top: int) -> int:
    return max(0, min(top, value)) if isinstance(value, int) and not isinstance(value, bool) else default


def load(path: Path = FILE, day: str | None = None) -> dict[str, Any]:
    """Ajustes siempre utilizables: lo que falte o no tenga sentido toma su valor normal.

    `solo` cambia las cantidades de un día suelto: {"2026-12-28": {"shorts": {"youtube": 5}}}.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}

    def part(parent: Any, key: str) -> dict:
        found = parent.get(key) if isinstance(parent, dict) else None
        return found if isinstance(found, dict) else {}

    hours, clean = part(raw, "horas"), {"paused": raw.get("pausado") is True, "auto": part(raw, "horas").get("modo") != "manual",
                                        "halves": part(raw, "horas").get("reparto") == "mitad",
                                        "count": {}, "hours": {},
                                        "notes": raw["indicaciones"].strip()[:600] if isinstance(raw.get("indicaciones"), str) else "",
                                        "excluded": [t for t in raw.get("temas_apagados") or [] if isinstance(t, str)]
                                        if isinstance(raw.get("temas_apagados"), list) else []}
    clean["pieces"] = {n: _number(part(raw, "trozos").get(n), 2, 3) for n in ("tiktok", "instagram")}
    clean["rescue"], clean["playlists"] = raw.get("segunda_oportunidad") is not False, raw.get("listas") is not False
    clean["channels"] = [c for c in raw.get("canales") if isinstance(c, str) and re.fullmatch(r"@[\w.\-·]{3,40}", c)][:12] if isinstance(raw.get("canales"), list) else []
    clean["orders"] = []
    for o in raw.get("pedidos") if isinstance(raw.get("pedidos"), list) else []:
        if isinstance(o, dict) and re.fullmatch(r"[\w-]{4,40}", str(o.get("id") or "")) and o.get("forma") in KINDS:
            idea, like = (o.get(k).strip() if isinstance(o.get(k), str) else "" for k in ("idea", "como"))
            if idea or like:
                clean["orders"].append({"id": o["id"], "form": o["forma"], "idea": idea[:500], "like": like[:40]})
    special = part(part(raw, "solo"), day or datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat())
    for form, name in KINDS.items():
        clean["count"][form] = {n: _number(part(special, name).get(n), _number(part(raw, name).get(n), DEFAULTS[form], LIMITS[form]), LIMITS[form])
                                for n in NETWORKS[form]}
        clean["hours"][form] = {}
        for network in NETWORKS[form]:
            listed = part(hours, name).get(network)
            clean["hours"][form][network] = sorted({h for h in listed if isinstance(h, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", h)}) \
                if isinstance(listed, list) else []
    return clean


def per_day(settings: dict[str, Any], form: str) -> int:
    """Vídeos que hay que crear al día: los que pide la red que más quiere."""
    return 0 if settings["paused"] else max(settings["count"][form].values())
