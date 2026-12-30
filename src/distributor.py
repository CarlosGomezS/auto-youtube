"""Publica el mismo Short en Instagram y TikTok a través de Buffer (plan gratuito, una sola clave).

TikTok solo deja publicar en abierto a aplicaciones auditadas y no admite las de uso personal: por eso se usa Buffer.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

import requests

from .media import MediaError, request

log = logging.getLogger("redes")

GRAPHQL, UPLOADS = "https://api.buffer.com", "https://uploads.buffer.com/uploads"


class BufferError(RuntimeError):
    """Buffer no ha aceptado la petición."""


def _query(key: str, query: str, attempts: int = 4) -> dict[str, Any]:
    body = request("POST", GRAPHQL, headers={"Authorization": f"Bearer {key}"}, json={"query": query},
                   attempts=attempts).json()
    if body.get("errors"):
        raise BufferError("; ".join(str(e.get("message")) for e in body["errors"])[:300])
    return body["data"]


def _upload(key: str, organization: str, video: Path) -> str:
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in
                    (("filename", "video.mp4"), ("organizationId", organization)))
    data = video.read_bytes()
    asset = request("POST", UPLOADS, timeout=600, data=data, headers={
        "Authorization": f"Bearer {key}", "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
        "Upload-Length": str(len(data)), "Upload-Metadata": meta}).json()
    if asset.get("status") == "failed" or not asset.get("id"):
        raise BufferError("Buffer no ha podido procesar el vídeo")
    return asset["id"]


def caption(script: dict[str, Any], limit: int) -> str:
    text = f"{script['title']}\n\n{script['description']}"
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0] + "…"


def _mutation(channel: str, service: str, asset: str, text: str, due: str = "", cover_ms: int = 1500) -> str:
    # Instagram exige el tipo de publicación; en ambas redes se declara que hay contenido creado con IA.
    metadata = {"instagram": "metadata: { instagram: { type: reel, shouldShareToFeed: true, isAiGenerated: true } }",
                "tiktok": "metadata: { tiktok: { isAiGenerated: true } }"}[service]
    return ("mutation { createPost(input: { text: %s, channelId: %s, schedulingType: automatic, mode: %s, "
            "needsApproval: false, %s, "
            "assets: [{ video: { id: %s, metadata: { thumbnailOffset: %d } } }] }) "
            "{ ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"
            % (json.dumps(text, ensure_ascii=False), json.dumps(channel),
               f"customScheduled, dueAt: {json.dumps(due)}" if due else "shareNow", metadata, json.dumps(asset), cover_ms))


def _outcome(key: str, post: str, checks: int = 5) -> tuple[str, str]:
    """(estado, enlace o error). La red tarda un rato en procesar el vídeo; si no contesta a tiempo se da por aceptado."""
    state = ""
    for _ in range(checks):
        time.sleep(40)  # pocas consultas: Buffer las cuenta al mes
        try:
            data = _query(key, "query { post(input: { id: %s }) { status externalLink error { message } } }" % json.dumps(post))["post"]
        except (requests.RequestException, MediaError, BufferError, KeyError, ValueError) as exc:
            log.warning("No se puede consultar el estado: %s", exc)
            return "", ""
        state = str(data.get("status") or "").lower()
        if state in ("sent", "error"):
            return state, data.get("externalLink") or (data.get("error") or {}).get("message") or ""
    return state, ""


def _channels(key: str, services: list[str]) -> tuple[str, list[dict[str, str]]]:
    """(organización, cuentas en las que se puede publicar solo)."""
    organization = _query(key, "query { account { organizations { id } } }")["account"]["organizations"][0]["id"]
    found = _query(key, "query { channels(input: { organizationId: %s }) { id service type } }" % json.dumps(organization))
    ready = []
    for channel in found["channels"]:
        service = channel["service"].lower()
        if service == "instagram" and channel.get("type") == "profile":
            log.warning("Instagram está conectado como cuenta personal: cámbiala a profesional en Instagram y en Buffer")
        elif service in services:
            ready.append({"id": channel["id"], "service": service})
    return organization, ready


def disconnected() -> list[str]:
    """Redes que Buffer ha perdido y hay que volver a conectar a mano."""
    key = os.environ.get("BUFFER_API_KEY", "").strip()
    if not key:
        return []
    try:
        organization = _query(key, "query { account { organizations { id } } }")["account"]["organizations"][0]["id"]
        found = _query(key, "query { channels(input: { organizationId: %s }) { service isDisconnected } }" % json.dumps(organization))["channels"]
        return sorted({c["service"].lower() for c in found if c["isDisconnected"]})
    except (requests.RequestException, MediaError, BufferError, KeyError, IndexError, TypeError, ValueError) as exc:
        log.warning("No se sabe si las cuentas siguen conectadas: %s", exc)
        return []


def ready_services(opts: dict[str, Any]) -> list[str]:
    key = os.environ.get("BUFFER_API_KEY", "").strip()
    return [c["service"] for c in _channels(key, opts["services"])[1]] if key and opts["enabled"] else []


def share_everywhere(video: Path, script: dict[str, Any], opts: dict[str, Any], plan: dict[str, str] | None = None,
                     posts: dict[str, str] | None = None) -> list[str]:
    """Devuelve las redes en las que se ha publicado o programado. Un fallo aquí nunca afecta a YouTube.

    `plan` dice cuándo sale en cada red (sin fecha, ahora mismo); en `posts` se apunta el identificador de cada publicación."""
    key = os.environ.get("BUFFER_API_KEY", "").strip()
    if not key or not opts["enabled"]:
        log.info("Otras redes sin configurar")
        return []
    done: list[str] = []
    try:
        organization, targets = _channels(key, opts["services"])
        if not targets:
            log.warning("En Buffer no hay ninguna cuenta de %s conectada", " ni ".join(opts["services"]))
            return []
        asset = _upload(key, organization, video)
        for channel in targets:
            service = channel["service"]
            mutation = _mutation(channel["id"], service, asset, caption(script, opts["caption_limit"]), (plan or {}).get(service, ""), script.get("cover_ms") or 1500)
            result = _query(key, mutation, attempts=1)["createPost"]  # sin reintentos: podría publicarse dos veces
            if result.get("message"):
                log.warning("%s: %s", service, result["message"])
            else:
                if posts is not None:
                    posts[service] = result["post"]["id"]
                if (plan or {}).get(service):
                    done.append(service)
                    log.info("%s: programado para %s", service, plan[service])
                    continue
                state, detail = _outcome(key, result["post"]["id"])
                if state == "error":
                    log.warning("%s no ha aceptado el vídeo: %s", service, detail)
                else:
                    done.append(service)
                    log.info("%s: %s %s", service, "publicado" if state == "sent" else "aceptado por Buffer", detail)
    except (requests.RequestException, MediaError, BufferError, KeyError, IndexError, TypeError, ValueError, OSError) as exc:
        log.warning("No se ha podido publicar en otras redes: %s", exc)
    return done
