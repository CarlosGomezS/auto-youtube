"""Pedidos hechos desde la app: «haz otro como este» y «cuéntame esta idea». Se guardan en ajustes.json y se crean en cuanto hay voz.

Solo biblioteca estándar: lo usa la comprobación rápida de los workflows."""
from __future__ import annotations

from typing import Any

ATTEMPTS = 3  # después se da por imposible, para no gastar cupo cada hora

def finished(order: str, entries: list[dict[str, Any]]) -> bool:
    mine = [e for e in entries if e.get("order") == order]
    return any(e["status"] == "uploaded" for e in mine) or len(mine) >= ATTEMPTS


def pending(settings: dict[str, Any], entries: list[dict[str, Any]], form: str) -> dict[str, str] | None:
    """El pedido más antiguo de ese formato que falta por crear."""
    if settings["paused"]:
        return None
    return next((o for o in settings["orders"] if o["form"] == form and not finished(o["id"], entries)), None)


def progress(settings: dict[str, Any], entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """{pedido: cómo va}, para enseñarlo en la app."""
    result = {}
    for order in settings["orders"]:
        done = next((e for e in entries if e.get("order") == order["id"] and e["status"] == "uploaded"), None)
        result[order["id"]] = ({"estado": "hecho", "video": done.get("youtube_id") or done["video_hash"], "titulo": done.get("title", "")} if done
                               else {"estado": "imposible" if finished(order["id"], entries) else "espera"})
    return result


def give_up(order: dict[str, str], state: Any) -> None:
    state.add(video_id=f"pedido:{order['id']}", source_title="", topic=f"pedido {order['id']}", status="rejected", order=order["id"])
