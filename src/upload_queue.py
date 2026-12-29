"""Cola de YouTube: vídeos ya creados que el canal no ha podido admitir por su tope diario. Se suben solos cuando hay hueco."""
from __future__ import annotations

import json
import logging
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import changes, planner, settings, vault
from .config import ROOT, load_config
from .logging_utils import setup_logging
from .quota import QuotaTracker
from .state_store import write_json

log = logging.getLogger("cola")

FOLDER = ROOT / "state" / "cola"


def add(name: str, form: str, video: Path, thumbnail: Path | None, body: dict[str, Any], when: str) -> None:
    url = vault.save(video, f"cola_{name}")
    if not url:
        raise RuntimeError("No se ha podido guardar el vídeo en la cola")
    thumb = vault.save(thumbnail, f"cola_{name}", ".jpg") if thumbnail else ""
    write_json(FOLDER / f"{name}.json", {"name": name, "form": form, "file": url, "thumb": thumb, "body": body, "when": when})


def waiting() -> list[dict[str, Any]]:
    """Primero los que aún llegan a su hora, por orden; al final, los que ya la han perdido, que no tienen prisa."""
    late = (datetime.now(timezone.utc) + timedelta(minutes=20)).timestamp()
    items = [json.loads(p.read_text(encoding="utf-8")) for p in FOLDER.glob("*.json")]
    return sorted(items, key=lambda i: ((t := datetime.fromisoformat(i["when"]).timestamp()) < late, t))


def moment(item: dict[str, Any], now: datetime) -> str:
    """Su hora, si aún se llega; si no, la siguiente buena que esté libre."""
    if datetime.fromisoformat(item["when"]) > now + timedelta(minutes=20):
        return item["when"]
    decided = settings.load()
    if decided["paused"]:
        return ""
    entries = [e for e in planner._entries(item["form"]) if e["video_hash"] != item["name"]]
    decided["count"][item["form"]] = {n: max(c, 1) if n == "youtube" else 0 for n, c in decided["count"][item["form"]].items()}
    return planner.plan(item["form"], decided, entries, now).get("youtube") or (now + timedelta(minutes=30)).isoformat(timespec="seconds")


def main() -> int:
    from .uploader import UploadError, UploadLimit, build_uploader_client, upload_thumbnail, upload_video
    setup_logging()
    items = waiting()
    if not items:
        log.info("No hay vídeos esperando")
        return 0
    cfg, client = load_config(), build_uploader_client()
    quota, failed = QuotaTracker(ROOT / cfg["state"]["quota_file"], cfg["quota"]), 0
    for item in items:
        when = moment(item, datetime.now(timezone.utc))
        if not when:
            break
        with tempfile.TemporaryDirectory() as folder:
            video = vault.load(item["file"], Path(folder) / "video.mp4")
            body = {**item["body"], "status": {**item["body"]["status"], "privacyStatus": "private", "publishAt": when}}
            try:
                video_id = upload_video(client, video, body, quota, False)
            except UploadLimit as exc:
                log.info("%s: se vuelve a probar en el próximo turno", exc)
                break
            except UploadError as exc:
                log.error("%s", exc)
                failed += 1
                continue
            known = changes.load().get(item["name"], {})
            changes.save(item["name"], {**known, "youtube_id": video_id, "plan": {**known.get("plan", {}), "youtube": when}})
            (FOLDER / f"{item['name']}.json").unlink()
            if item["thumb"]:
                upload_thumbnail(client, video_id, vault.load(item["thumb"], Path(folder) / "portada.jpg"), quota)
                vault.remove(item["thumb"])
            vault.remove(item["file"])
            log.info("«%s» sale el %s", body["snippet"]["title"], when)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
