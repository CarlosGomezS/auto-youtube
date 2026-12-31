"""Decide cuándo sale cada vídeo en cada red. Solo biblioteca estándar: también lo usa la comprobación rápida de los workflows.

Los vídeos se crean de madrugada, para tenerlos todos listos a las 5, y se dejan programados para las mejores horas. En modo automático
esas horas salen de tres cosas: lo que dicen los estudios sobre España, a qué horas ve la gente ESTOS vídeos y qué tal les ha ido
a los publicados a cada hora. Al principio manda lo primero; con las semanas, lo segundo y lo tercero.
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from . import changes, orders, piece_plan, settings as S

LOCAL = ZoneInfo("Europe/Madrid")
HOURS_FILE = S.ROOT / "state" / "horas.json"
STATE = {"short": S.ROOT / "state" / "processed.json", "long": S.ROOT / "state" / "processed_long.json"}
FIRST, LAST = 9, 23
# Punto de partida: picos de mediodía (13-15) y tarde-noche (18-22) en España.
PRIOR = {9: .05, 10: .05, 11: .10, 12: .20, 13: .45, 14: .45, 15: .30, 16: .25, 17: .40, 18: .65, 19: .60, 20: .60, 21: .65, 22: .40, 23: .10}
PROOF = 14
MINUTES = {"youtube": 10, "tiktok": 0, "instagram": 20}  # no todo a la vez


def hour_values(curve: dict[int, float], days: float, marks: dict[int, list[float]]) -> dict[int, dict[str, float]]:
    """Valor de cada hora. `curve`: visitas ganadas por hora del día; `marks`: notas de los vídeos publicados a esa hora."""
    total = sum(curve.values())
    mean = total / 24 if total else 0
    trust = min(1.0, days / 14) if total >= 500 else 0.0
    values = {}
    for hour in range(FIRST, LAST + 1):
        # Un vídeo recién publicado vive sobre todo sus dos primeras horas.
        ahead = (curve.get(hour, 0) + curve.get((hour + 1) % 24, 0)) / 2
        audience = trust * max(-1.0, min(1.0, math.log((ahead + mean * .2) / (mean * 1.2)))) if mean else 0.0
        near = [(m, 1 if h == hour else .35) for h in (hour - 1, hour, hour + 1) for m in marks.get(h, [])]
        result = sum(m * w for m, w in near) / (sum(w for _, w in near) + PROOF)  # dos o tres aciertos no hacen buena una hora
        values[hour] = {"valor": round(PRIOR[hour] + audience + result, 3), "partida": PRIOR[hour], "audiencia": round(audience, 3),
                        "resultado": round(result, 3), "videos": len(marks.get(hour, []))}
    return values


HALVES = (range(10, 14), range(16, 22))  # mañana y tarde: Carlos quiere la mitad en cada una, para ver qué funciona mejor


def split_hours(values: dict[int, dict[str, float]], count: int, minute: int = 0) -> list[str]:
    """La mitad por la mañana y la mitad por la tarde, cada una en sus mejores horas. Si son impares, el que sobra va por la tarde."""
    morning, evening = ({h: v for h, v in values.items() if h in half} for half in HALVES)
    return best_hours(morning, count // 2, minute) + best_hours(evening, count - count // 2, minute)


def best_hours(values: dict[int, dict[str, float]], count: int, minute: int = 0) -> list[str]:
    """Las mejores horas, separadas entre sí para que los vídeos no se quiten sitio."""
    gap = 3 if count <= 3 else 2
    chosen: list[int] = []
    while len(chosen) < count and gap:
        options = [h for h in values if all(abs(h - c) >= gap for c in chosen)]
        if options:
            chosen.append(max(options, key=lambda h: values[h]["valor"]))
        else:
            gap -= 1
    return [f"{h:02d}:{minute:02d}" for h in sorted(chosen)]


def hours_for(form: str, network: str, settings: dict[str, Any], learned: dict[str, Any] | None = None) -> list[str]:
    count = settings["count"][form][network]
    manual = settings["hours"][form][network]
    if not settings["auto"] and manual:
        return manual[:count] if len(manual) >= count else manual
    if learned is None:
        try:
            learned = json.loads(HOURS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            learned = {}
    saved = (learned.get(form) or {}).get(network) or {}
    values = {int(h): v for h, v in saved.items()} or hour_values({}, 0, {})
    return (split_hours if settings.get("halves") and count <= 6 else best_hours)(values, count, (MINUTES[network] + 30 * (form == "long")) % 60)  # el largo, media hora después del corto


def full(form: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Historial con los cambios de la app y, en los cortos, los trozos de los largos: también ocupan hora."""
    return changes.apply(entries + (piece_plan.as_entries() if form == "short" else []))


def _entries(form: str) -> list[dict[str, Any]]:
    try:
        return full(form, json.loads(STATE[form].read_text(encoding="utf-8"))["entries"])
    except (OSError, ValueError, KeyError):
        return []


def made_today(entries: list[dict[str, Any]], now: datetime, statuses: tuple[str, ...] = ("uploaded",)) -> int:
    """Los pedidos hechos desde la app son un extra: no quitan sitio a los del día."""
    today = now.astimezone(LOCAL).date()
    return sum(e["status"] in statuses and not e.get("order") and datetime.fromisoformat(e["date"]).astimezone(LOCAL).date() == today for e in entries)


def plan(form: str, settings: dict[str, Any], entries: list[dict[str, Any]], now: datetime | None = None,
         learned: dict[str, Any] | None = None, extra: bool = False) -> dict[str, str]:
    """{red: momento en UTC} para el próximo vídeo. Vacío si ya está todo programado para hoy y mañana.

    `extra`: es un pedido de la app, que se añade a los del día."""
    now = now or datetime.now(timezone.utc)
    local, soon = now.astimezone(LOCAL), now + timedelta(minutes=20)
    wanted = {n: c for n, c in settings["count"][form].items() if c}
    if not wanted or settings["paused"]:
        return {}
    taken = {n: [(datetime.fromisoformat(e["plan"][n]), bool(e.get("order"))) for e in entries if (e.get("plan") or {}).get(n)] for n in wanted}

    def free(network: str, day: datetime) -> list[datetime]:
        mine = [(t, o) for t, o in taken[network] if t.astimezone(LOCAL).date() == day.date()]
        used, extras = [t for t, _ in mine], sum(o for _, o in mine)
        if not extra and len(used) - extras >= wanted[network]:
            return []

        def at(hours: list[str]) -> list[datetime]:
            return [day.replace(hour=int(h[:2]), minute=int(h[3:]), second=0, microsecond=0).astimezone(timezone.utc) for h in hours]

        slots = at(hours_for(form, network, settings, learned))
        if extra or extras:  # más vídeos ese día: más huecos, sin pisar las horas elegidas a mano
            more = {**settings, "auto": True, "count": {form: {network: min(8, wanted[network] + extras + extra)}}}
            manual = [] if settings["auto"] else slots
            slots = [] if extra else slots
            slots += [s for s in at(hours_for(form, network, more, learned)) if all(abs((s - m).total_seconds()) > 1800 for m in manual)]
            slots.sort()
        return [s for s in slots if s >= soon and all(abs((s - t).total_seconds()) > 1800 for t in used)]

    lead = max(wanted, key=lambda n: (wanted[n], n == "youtube"))
    for ahead in (0, 1):
        day = (local + timedelta(days=ahead)).replace(hour=12)
        first = free(lead, day)
        if not first:
            continue
        moments = {lead: first[0]}
        for network in wanted:
            options = free(network, day)
            if network != lead and options:
                moments[network] = min(options, key=lambda s: abs((s - first[0]).total_seconds()))
        return {n: t.isoformat(timespec="seconds") for n, t in moments.items()}
    return {}


def voice_left(now: datetime) -> bool:
    """False si hoy ya se ha agotado el cupo de voz: no tiene sentido empezar un vídeo hasta que se renueve."""
    day = now.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()
    for path in (S.ROOT / "state").glob("voz_*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("dia") == day and data.get("agotada"):
            return False
    return True


def needed(form: str, now: datetime | None = None) -> bool:
    """¿Hace falta crear otro vídeo ahora? (turnos automáticos)"""
    now = now or datetime.now(timezone.utc)
    settings, entries = S.load(), _entries(form)
    if not voice_left(now):
        return False
    if orders.pending(settings, entries, form) and plan(form, settings, entries, now, extra=True):
        return True
    return made_today(entries, now) < S.per_day(settings, form) and bool(plan(form, settings, entries, now))


def follow(form: str, since: str, now: datetime | None = None) -> bool:
    """¿Se encadena otro vídeo? Solo si el turno que empezó en `since` ha publicado uno: así un fallo no se repite en bucle."""
    start = datetime.fromisoformat(since.replace("Z", "+00:00"))
    done = any(e["status"] == "uploaded" and not e.get("piece") and datetime.fromisoformat(e["date"]) >= start for e in _entries(form))
    return done and needed(form, now)


if __name__ == "__main__":  # python -m src.planner short [inicio del turno anterior]
    if len(sys.argv) > 2:
        answer = str(follow(sys.argv[1], sys.argv[2])).lower()
    else:
        answer = "true" if os.environ.get("GITHUB_EVENT_NAME") not in ("schedule", "push") or needed(sys.argv[1]) else "false"
    print("Hace falta un vídeo:", answer)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"falta={answer}\n")
