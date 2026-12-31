"""Cambia un vídeo que aún no ha salido (o el título de uno publicado). Lo lanza la app a través del workflow «Cambios desde la app».

    ACCION=titulo|mover|cancelar VIDEO=ID VALOR=... python -m src.manage
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from google.auth.exceptions import GoogleAuthError

from . import changes, owner, planner
from .distributor import BufferError, _query
from .logging_utils import setup_logging
from .media import MediaError

log = logging.getLogger("cambios")

VIDEOS = "https://www.googleapis.com/youtube/v3/videos"
WRITABLE = ("privacyStatus", "publishAt", "license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")
FAILURES = (requests.RequestException, GoogleAuthError, MediaError, BufferError, KeyError, IndexError, TypeError, ValueError)


class ChangeError(RuntimeError):
    """No se puede hacer el cambio."""


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def moved(plan: dict[str, str], pending: list[str], wanted: datetime, now: datetime) -> dict[str, str]:
    """Todas las redes se mueven a la vez y conservan los minutos que las separan."""
    first = min(datetime.fromisoformat(plan[n]) for n in pending)
    result = {n: _iso(wanted + (datetime.fromisoformat(plan[n]) - first)) for n in pending}
    if wanted < now + timedelta(minutes=10):
        raise ChangeError("Esa hora ya ha pasado o está demasiado cerca")
    if wanted > now + timedelta(days=60):
        raise ChangeError("Como mucho, a 60 días vista")
    return result


def without_dead_links(description: str, deleted: set[str]) -> str:
    """Quita las líneas que enlazan a vídeos ya borrados."""
    kept = [line for line in description.split("\n") if not any(f"youtu.be/{v}" in line for v in deleted)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def youtube_body(current: dict[str, Any], action: str, title: str, when: str) -> tuple[str, dict[str, Any]]:
    """(partes, cuerpo). YouTube borra lo que no se le devuelve: por eso se parte de lo que ya hay."""
    if action == "titulo":
        snippet = {k: current["snippet"][k] for k in ("description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage")
                   if k in current["snippet"]}
        snippet["description"] = without_dead_links(snippet.get("description", ""), {v for v, c in changes.load().items() if c.get("deleted")})
        return "snippet", {"id": current["id"], "snippet": {**snippet, "title": title}}
    status = {k: current["status"][k] for k in WRITABLE if k in current["status"]}
    status["privacyStatus"] = "private"
    status.pop("publishAt", None)
    if action == "ya":
        status["privacyStatus"] = "public"
    return "status", {"id": current["id"], "status": {**status, **({"publishAt": when} if action == "mover" else {})}}


def on_youtube(session: Any, video: str, action: str, title: str, when: str) -> None:
    found = session.get(VIDEOS, params={"part": "snippet,status", "id": video}, timeout=60)
    found.raise_for_status()
    items = found.json().get("items") or []
    if not items:
        raise ChangeError("YouTube no encuentra ese vídeo")
    part, body = youtube_body(items[0], action, title, when)
    session.put(VIDEOS, params={"part": part}, json=body, timeout=60).raise_for_status()


def delete_on_youtube(session: Any, video: str, title: str) -> None:
    """Borra UN vídeo para siempre. El título tiene que coincidir con el que tiene en YouTube: así no se borra otro por error."""
    found = session.get(VIDEOS, params={"part": "snippet", "id": video}, timeout=60)
    found.raise_for_status()
    items = found.json().get("items") or []
    if not items:
        log.info("YouTube ya no tiene ese vídeo")
        return
    if items[0]["snippet"]["title"].strip() != title.strip() or not title.strip():
        raise ChangeError("El título no coincide: no se borra nada")
    session.delete(VIDEOS, params={"id": video}, timeout=60).raise_for_status()
    for wait in (2, 10, 30, 60):  # YouTube tarda un poco en dejar de mostrarlo
        time.sleep(wait)
        after = session.get(VIDEOS, params={"part": "id", "id": video}, timeout=60)
        after.raise_for_status()
        if not after.json().get("items"):
            return
    raise ChangeError("YouTube todavía lo muestra: compruébalo en Studio")


def buffer_mutation(post: str, action: str, text: str, when: str) -> str:
    if action == "cancelar":
        return "mutation { deletePost(input: { id: %s }) { __typename ... on VoidMutationError { message } } }" % json.dumps(post)
    fields = f"text: {json.dumps(text, ensure_ascii=False)}, " if action == "titulo" else ""
    return ("mutation { editPost(input: { id: %s, %sschedulingType: automatic, mode: customScheduled, dueAt: %s }) "
            "{ __typename ... on MutationError { message } } }" % (json.dumps(post), fields, json.dumps(when)))


def on_buffer(key: str, post: str, action: str, title: str, when: str) -> None:
    text = ""
    if action == "titulo":  # la primera línea es el título; el resto se conserva
        old = _query(key, "query { post(input: { id: %s }) { text } }" % json.dumps(post))["post"]["text"] or ""
        text = "\n".join([title, *old.split("\n")[1:]])
    answer = next(iter(_query(key, buffer_mutation(post, action, text, when), attempts=1).values()))
    if answer.get("message"):
        raise ChangeError(answer["message"])
    if action != "cancelar":  # se comprueba que ha quedado como se pidió
        after = _query(key, "query { post(input: { id: %s }) { text dueAt assets { __typename } } }" % json.dumps(post))["post"]
        due = datetime.fromisoformat(after["dueAt"].replace("Z", "+00:00"))
        if abs((due - datetime.fromisoformat(when)).total_seconds()) > 90 or not after["assets"] or (text and after["text"] != text):
            raise ChangeError("Buffer no lo ha dejado como se pidió: míralo en buffer.com")


def main() -> int:
    setup_logging()
    action, video, value = (os.environ.get(n, "").strip() for n in ("ACCION", "VIDEO", "VALOR"))
    if action not in ("titulo", "mover", "cancelar", "borrar", "ya") or not re.fullmatch(r"[\w-]{8,40}", video):
        log.error("Petición no válida")
        return 1
    now = datetime.now(timezone.utc)
    entry = next((e for form, path in planner.STATE.items() if path.exists() for e in planner.full(form, json.loads(path.read_text(encoding="utf-8"))["entries"])
                  if video in (e.get("youtube_id"), e["video_hash"]) and e["status"] == "uploaded"), None)
    if not entry:
        log.error("Ese vídeo no está en el historial")
        return 1
    if action == "borrar":
        try:
            session = owner.session("cambiar")
            if not session or video != entry.get("youtube_id"):
                raise ChangeError("Falta el permiso de YouTube o el identificador no es de YouTube")
            delete_on_youtube(session, video, value)
        except (ChangeError, *FAILURES) as exc:
            log.error("%s", exc.response.text[:200] if isinstance(exc, requests.HTTPError) and exc.response is not None else exc)
            return 1
        changes.save(video, {**changes.load().get(video, {}), "cancelled": True, "deleted": True, "off": sorted({*(entry.get("plan") or {}), "youtube"})})
        log.info("Borrado de YouTube: %s", video)
        return 0
    plan, posts = entry.get("plan") or {}, entry.get("posts") or {}
    pending = [n for n, t in plan.items() if datetime.fromisoformat(t) > now + timedelta(minutes=5)]
    title = re.sub(r"[<>\s]+", " ", value).strip()[:100] if action == "titulo" else ""
    known = changes.load().get(video, {})
    failed: list[str] = []
    try:
        if action == "titulo" and len(title) < 3:
            raise ChangeError("El título está vacío")
        if action != "titulo" and not pending:
            raise ChangeError("Ese vídeo ya ha salido")
        new = moved(plan, pending, datetime.fromisoformat(value.replace("Z", "+00:00")), now) if action == "mover" else {n: _iso(now + timedelta(minutes=2)) for n in pending} if action == "ya" else {}
        targets = [n for n in (pending if action != "titulo" else ["youtube", *(n for n in pending if n != "youtube")])
                   if (entry.get("youtube_id") if n == "youtube" else posts.get(n))]
        # Primero YouTube: si falta el permiso, no se toca nada y todas las redes siguen iguales.
        session = owner.session("cambiar") if "youtube" in targets else None
        if "youtube" in targets and not session:
            raise ChangeError("Falta el permiso de YouTube para cambiar vídeos. En la app: Mando > Conexiones")
    except (ChangeError, ValueError, GoogleAuthError) as exc:
        log.error("%s", exc)
        return 1
    for network in sorted(targets, key=lambda n: n != "youtube"):
        try:
            if network == "youtube":
                on_youtube(session, entry["youtube_id"], action, title, new.get(network, ""))
            else:
                on_buffer(os.environ.get("BUFFER_API_KEY", "").strip(), posts[network], action, title, new.get(network, plan[network]))
        except (ChangeError, *FAILURES) as exc:
            detail = exc.response.text[:200] if isinstance(exc, requests.HTTPError) and exc.response is not None else str(exc)
            log.error("%s: %s", network, detail)
            failed.append(network)
            if network == "youtube":
                break  # no se deja cada red por su lado
            continue
        if action == "titulo":
            known["title"] = title
        elif action in ("mover", "ya"):
            known.setdefault("plan", {})[network] = new[network]
        else:
            known["off"] = sorted({*known.get("off", []), network})
            known["cancelled"] = set(known["off"]) >= set(plan)
        changes.save(video, known)
        log.info("%s: hecho", network)
    return 1 if failed else 0


def several() -> int:
    """Para borrar varios de una vez: identificadores separados por espacios y sus títulos exactos, uno por línea y en el mismo orden."""
    videos, titles = os.environ.get("VIDEO", "").split(), os.environ.get("VALOR", "").strip().splitlines()
    if os.environ.get("ACCION", "").strip() != "borrar" or len(videos) < 2:
        return main()
    if len(videos) != len(titles) or len(set(videos)) != len(videos):
        log.error("Tiene que haber un título por cada vídeo: no se borra nada")
        return 1
    failed = 0
    for video, title in zip(videos, titles):
        os.environ["VIDEO"], os.environ["VALOR"] = video, title
        failed += main()
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(several())
