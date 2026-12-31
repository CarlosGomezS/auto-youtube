"""Toma el pulso a las tres redes y prepara state/panel.json, los datos que muestra la app (docs/index.html)."""
from __future__ import annotations

import json
import logging
import os
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

from . import alerts, audience, distributor, learning, observe, orders, piece_plan, planner, replies, settings
from .config import ROOT, load_config, require_env
from .logging_utils import setup_logging
from .outlier_finder import build_youtube_reader
from .state_store import write_json

log = logging.getLogger("panel")

STATE = ROOT / "state"
AUDIENCE_EVERY = 350  # minutos: YouTube renueva estos datos una vez al día
BUFFER_EVERY = 110  # minutos: Buffer cuenta las consultas al mes


def _read(name: str, default: Any) -> Any:
    path = STATE / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def seconds(text: str) -> int:
    """PT1M5S -> 65"""
    found = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", text or "")
    return sum(int(n or 0) * f for n, f in zip(found.groups(), (86400, 3600, 60, 1))) if found else 0


def youtube_stats(youtube: Any, ids: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Estadísticas públicas de los vídeos y del canal. Dos o tres unidades de cuota."""
    now, rows, channel = datetime.now(timezone.utc), [], {}
    for start in range(0, len(ids), 50):
        for v in youtube.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids[start:start + 50])).execute().get("items", []):
            stats, sent = v.get("statistics", {}), v["snippet"]["publishedAt"]
            rows.append({"id": v["id"], "vistas": int(stats.get("viewCount", 0)), "me_gusta": int(stats.get("likeCount", 0)),
                         "comentarios": int(stats.get("commentCount", 0)), "publicado": sent, "publico": v.get("status", {}).get("privacyStatus", "public") == "public", "segundos": seconds(v.get("contentDetails", {}).get("duration", "")), "dias": round(learning._days(sent, now), 2)})
            channel.setdefault("id", v["snippet"]["channelId"])
    if channel:
        found = youtube.channels().list(part="snippet,statistics", id=channel["id"]).execute()["items"][0]
        channel.update(nombre=found["snippet"]["title"], suscriptores=int(found["statistics"].get("subscriberCount", 0)),
                       visitas=int(found["statistics"].get("viewCount", 0)))
    return rows, channel


def take_pulse(pulse: dict[str, Any], rows: list[dict[str, Any]], channel: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Anota las visitas ganadas desde la última lectura: así se sabe a qué horas ve la gente los vídeos."""
    local, last = now.astimezone(planner.LOCAL), pulse.get("ultimas", {})
    before = datetime.fromisoformat(pulse["fecha"]) if pulse.get("fecha") else None
    gained = {}
    for row in rows:
        for name, n in row["networks"].items():
            if n.get("views") is None:
                continue
            key = f"{name}:{row['id']}"
            # Un vídeo que se ve por primera vez no «gana» de golpe todo lo que ya tenía.
            fresh = key not in last and n["days"] < 0.2
            gained[name] = gained.get(name, 0) + max(0, n["views"] - last.get(key, 0 if fresh else n["views"]))
            last[key] = n["views"]
    day = pulse.setdefault("dias", {}).setdefault(local.date().isoformat(), {})
    for name, value in gained.items():
        day[name] = day.get(name, 0) + value
    if channel:
        day["suscriptores"] = channel["suscriptores"]
    if before and now - before < timedelta(hours=3) and gained.get("youtube"):
        # Si la lectura se ha retrasado, se reparte entre las horas transcurridas.
        hours = pulse.setdefault("horas", {})
        steps = max(1, round((now - before).total_seconds() / 3600))
        for i in range(steps):
            slot = (now - timedelta(hours=i)).astimezone(planner.LOCAL).strftime("%Y-%m-%dT%H")
            hours[slot] = round(hours.get(slot, 0) + gained["youtube"] / steps, 1)
        pulse["horas"] = dict(sorted(hours.items())[-24 * 45:])
    pulse["dias"] = dict(sorted(pulse["dias"].items())[-365:])
    pulse.update(ultimas=last, fecha=now.isoformat(timespec="seconds"))
    return pulse


def learn_hours(pulse: dict[str, Any], rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """{formato: {red: {hora: valor}}}, lo que usa el planificador."""
    curve: dict[int, float] = {}
    for slot, value in pulse.get("horas", {}).items():
        curve[int(slot[-2:])] = curve.get(int(slot[-2:]), 0) + value
    days = len({slot[:10] for slot in pulse.get("horas", {})})
    result: dict[str, Any] = {}
    for form, networks in settings.NETWORKS.items():
        result[form] = {}
        for network in networks:
            marks: dict[int, list[float]] = {}
            for row in rows.get(form, []):
                n = row["networks"].get(network) or {}
                if n.get("mark") is not None and n.get("sent"):
                    hour = datetime.fromisoformat(n["sent"].replace("Z", "+00:00")).astimezone(planner.LOCAL).hour
                    marks.setdefault(hour, []).append(n["mark"])
            result[form][network] = planner.hour_values(curve, days, marks)
    return result


def voice_today() -> dict[str, Any]:
    from .narrator import _voice_day
    used, gone = 0, False
    for path in STATE.glob("voz_*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("dia") == _voice_day():
            used, gone = used + sum(data["usos"].values()), gone or data["agotada"]
    return {"usadas": used, "tope": 20, "agotada": gone}


def summary(rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Totales por red y formato, y la media de cada una."""
    table: dict[str, Any] = {}
    for form, videos in rows.items():
        for row in videos:
            for name, n in row["networks"].items():
                if n.get("views") is not None:
                    table.setdefault(form, {}).setdefault(name, []).append(n)
    return {form: {name: {"videos": len(group), "visitas": sum(n["views"] for n in group),
                          "mediana": statistics.median(n["views"] for n in group),
                          **{k: sum(n.get(k) or 0 for n in group) for k in ("likes", "comments", "shares", "saves")}}
                   for name, group in networks.items()} for form, networks in table.items()}


def first_day(known: dict[str, Any], rows: dict[str, list[dict[str, Any]]], now: datetime) -> dict[str, Any]:
    """Visitas de cada vídeo en su primer día, sumando redes. Es lo único comparable entre uno de hoy y otro de hace un mes."""
    for form, videos in rows.items():
        for v in videos:
            sent = [n["sent"] for n in v["networks"].values() if n.get("sent")]
            seen = [n["views"] for n in v["networks"].values() if n.get("views") is not None]
            if not sent or not seen:
                continue
            start = min(datetime.fromisoformat(s.replace("Z", "+00:00")) for s in sent)
            age = (now - start).total_seconds() / 86400
            if age <= 1 or (v["id"] not in known and age <= 2):
                known[v["id"]] = {"dia": start.astimezone(planner.LOCAL).date().isoformat(), "forma": form, "vistas": sum(seen), "cerrado": False}
            elif v["id"] in known:
                known[v["id"]]["cerrado"] = True
    return dict(list(known.items())[-600:])


def progress(known: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Por día de publicación: lo que consigue en su primer día un vídeo normal. Si sube, es que se está aprendiendo."""
    result: dict[str, list[dict[str, Any]]] = {}
    for form in settings.NETWORKS:
        days: dict[str, list[dict[str, Any]]] = {}
        for k in known.values():
            if k["forma"] == form:
                days.setdefault(k["dia"], []).append(k)
        result[form] = [{"dia": d, "videos": len(g), "mediana": statistics.median(k["vistas"] for k in g), "mejor": max(k["vistas"] for k in g),
                         "cerrado": all(k["cerrado"] for k in g)} for d, g in sorted(days.items())][-30:]
    return result


def observed(rows: dict[str, list[dict[str, Any]]], pulse: dict[str, Any], decided: dict[str, Any], entries: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Cuánto lleva visto de cada cosa."""
    videos = [v for group in rows.values() for v in group]
    seen = [n for v in videos for n in v["networks"].values() if n.get("views") is not None]
    return {"videos": sum(v.get("score") is not None for v in videos), "visitas": sum(n["views"] for n in seen), "gestos": sum((n.get(k) or 0) for n in seen for k in ("likes", "shares", "saves")),
            "comentarios": sum(n.get("comments") or 0 for n in seen), "curvas": sum("curva" in (v.get("retencion") or {}) for v in videos), "horas": len(pulse.get("horas", {})),
            "titulos": len(_read("rescates.json", {})), "canales": len(_read("canales.json", {})),
            "decisiones": sum(len(x) for x in observe.owner_choices([e for group in entries.values() for e in group], decided).values())}


def main() -> int:
    setup_logging()
    os.environ["VIDEO_FORMAT"] = "short"
    cfg = load_config()
    now, decided = datetime.now(timezone.utc), settings.load()
    entries = {f: planner.full(f, _read(p.name, {"entries": []})["entries"]) for f, p in planner.STATE.items()}
    replicas = _read("replicas.json", [])
    ids = [e["youtube_id"] for f in entries for e in entries[f] if e.get("youtube_id")][-300:]
    youtube = build_youtube_reader(require_env("YOUTUBE_API_KEY"))
    stats, channel = youtube_stats(youtube, ids)
    manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    pulse = _read("pulso.json", {})
    if os.environ.get("PROBAR_AVISO") == "true":
        log.info("Aviso de prueba: %s", "enviado" if alerts.send("¡Funciona!", "Aquí te avisaré cuando un vídeo se dispare o haga falta algo.") else "no se ha podido enviar; revisa el secreto NTFY_TOPIC")
    posts, asked = pulse.get("buffer", []), pulse.get("buffer_fecha")
    if not asked or now - datetime.fromisoformat(asked) > timedelta(minutes=BUFFER_EVERY) or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        fresh = learning.buffer_metrics()
        if fresh:
            posts = pulse["buffer"] = fresh[:200]
            pulse["buffer_fecha"] = now.isoformat(timespec="seconds")
        pulse["desconectadas"] = distributor.disconnected()
    aliases = {r["title"]: r["youtube_id"] for r in replicas}
    texts = {r["youtube_id"]: " ".join(s["narration"] for s in r["scenes"]) for r in replicas}
    alive = {r["id"] for r in stats}
    rows = {}
    texts |= {e["youtube_id"]: e["text"] for e in entries["short"] if e.get("youtube_id") and e.get("text")}
    forms = {e["youtube_id"]: form for form, group in entries.items() for e in group if e.get("youtube_id")}
    heard = _read("audiencia.json", {})
    if manual or not heard.get("fecha") or now - datetime.fromisoformat(heard["fecha"]) > timedelta(minutes=AUDIENCE_EVERY):
        heard = audience.update([{"id": r["id"], "seconds": r["segundos"], "text": texts.get(r["id"], ""), "form": forms.get(r["id"], "short")} for r in stats], now, youtube)
    for form in entries:
        found = learning.gather(entries[form], stats, posts if form == "short" else [], aliases, now)
        # Fuera los que ya no están en YouTube, salvo los que esperan su hora o viven en otra red.
        for row in found:
            row["text"] = row["text"] or texts.get(row["id"], "")
        rows[form] = learning.score([r for r in found if not r.get("cancelled") and (r["id"] in alive or r["networks"] or any(t > now.isoformat() for t in r["plan"].values()))])
    pulse = take_pulse(pulse, [r for f in rows for r in rows[f]], channel, now)
    pulse["primer_dia"] = first_day(pulse.get("primer_dia", {}), rows, now)
    alerts.run(rows, now.astimezone(planner.LOCAL), heard.get("permisos", {}), pulse.get("desconectadas", []), pulse.setdefault("avisados", {}))
    if channel.get("id") and os.environ.get("GEMINI_API_KEY", "").strip():
        replies.update(youtube, channel["id"], cfg)
    hours = learn_hours(pulse, rows)
    write_json(STATE / "pulso.json", pulse)
    write_json(STATE / "horas.json", hours)
    chosen = {form: {n: planner.hours_for(form, n, {**decided, "auto": True}, hours) for n in networks}
              for form, networks in settings.NETWORKS.items()}
    from .themes import EMOTIVE_FIELDS
    curve: dict[str, float] = {}
    for slot, value in pulse.get("horas", {}).items():
        curve[slot[-2:]] = round(curve.get(slot[-2:], 0) + value, 1)
    write_json(STATE / "panel.json", {
        "fecha": now.isoformat(timespec="seconds"), "buffer_fecha": pulse.get("buffer_fecha"), "canal": channel,
        "resumen": summary(rows), "dias": dict(list(pulse["dias"].items())[-60:]), "curva": curve,
        "dias_de_curva": len({s[:10] for s in pulse.get("horas", {})}), "horas": hours, "horas_recomendadas": chosen,
        "horas_reparto": {name: {form: {n: planner.hours_for(form, n, {**decided, "auto": True, "halves": name == "mitad"}, hours) for n in networks} for form, networks in chosen.items()}
                          for name in ("mitad", "libre")},
        "lecciones": _read("lecciones.json", {}), "progreso": progress(pulse["primer_dia"]), "permisos": {**heard.get("permisos", {}), "falta_api": bool(heard.get("falta_api")), "avisos": bool(os.environ.get("NTFY_TOPIC", "").strip())},
        "audiencia": {k: heard[k] for k in ("horas", "visitas_shorts_90", "ingresos", "horas_dia") if k in heard},
        "diario": _read("diario.json", [])[-20:], "observa": observed(rows, pulse, decided, entries),
        "trozos": {"esperan": sum(i["status"] == "pending" for i in piece_plan.load()), "hechos": sum(i["status"] == "uploaded" for i in piece_plan.load())},
        "rescates": _read("rescates.json", {}), "listas": _read("listas.json", {}), "canales": _read("canales.json", {}), "semana": _read("semana.json", None),
        "pedidos": {k: v for form in entries for k, v in orders.progress({**decided, "orders": [o for o in decided["orders"] if o["form"] == form]}, entries[form]).items()}, "voz": voice_today(), "temas": EMOTIVE_FIELDS,
        "ventajas": {form: {f: {v: [round(a, 3), n] for v, (a, n) in learning.effects(rows[form], f).items()} for f in (*learning.FEATURES, *observe.TRAITS)}
                     for form in rows},
        "tendencias": {form: _read(f"tendencias_{form}.json", [])[-20:] for form in rows},
        "pendientes": [{"titulo": r["title"], "faltan": [n for n in cfg["social"]["services"] if n not in r["done"]]}
                       for r in replicas if set(cfg["social"]["services"]) - set(r["done"])],
        "videos": sorted([{**{k: v for k, v in r.items() if k not in ("posts", "theme")}, "form": form, "text": r["text"][:1500]}
                          for form in rows for r in rows[form]], key=lambda r: r["date"], reverse=True)[:400]})
    log.info("Panel al día: %d vídeos, %s suscriptores", sum(map(len, rows.values())), channel.get("suscriptores"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
