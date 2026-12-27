"""Historial persistente: evita repetir vídeos y temas, y limita las subidas diarias."""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STOPWORDS = set(
    "a al algo ante asi aun aunque cada como con contra cual cuando de del desde donde dos el ella ellos en entre era es "
    "esa ese eso esta este esto fue ha han hasta hay la las le les lo los mas me mi muy nada ni no nos o para pero por "
    "porque que quien se ser si sin sobre son su sus tan te tu un una uno unos y ya yo "
    "the an and are as at be but by did do does for from has have how i in is it its my of on or so that this to was "
    "we what when where which who why will with you your".split()
)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def normalize_topic(text: str) -> str:
    """'¡El MISTERIO de Tunguska! #shorts' -> 'misterio tunguska'."""
    text = re.sub(r"#\w+", " ", text)
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    words = re.findall(r"\w+", text)
    return " ".join(sorted({w for w in words if w not in STOPWORDS and (len(w) > 2 or w.isdigit())}))


def write_json(path: Path, data: Any) -> None:
    """Escritura atómica: un corte a medias no deja el historial corrupto."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class StateStore:
    def __init__(self, path: str | Path, similarity: float = 0.6):
        self.path = Path(path)
        self.similarity = similarity
        # Si el JSON está corrupto debe fallar: seguir en blanco repetiría vídeos.
        self.data = (json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists()
                     else {"version": 1, "entries": []})

    @property
    def entries(self) -> list[dict[str, Any]]:
        return self.data["entries"]

    def video_seen(self, video_id: str) -> bool:
        return any(e["video_hash"] == sha(video_id) for e in self.entries)

    def topic_seen(self, topic: str) -> bool:
        normalized = normalize_topic(topic)
        if not normalized:
            return False
        digest, words = sha(normalized), set(normalized.split())
        for entry in self.entries:
            if digest in (entry["topic_hash"], entry.get("source_topic_hash")):
                return True
            previous = set(entry.get("topic", "").split())
            if previous and len(words & previous) / len(words | previous) >= self.similarity:
                return True
        return False

    def made_today(self, *statuses: str) -> int:
        today = datetime.now(timezone.utc).date().isoformat()
        return sum(e["status"] in statuses and e["date"][:10] == today for e in self.entries)

    def recent(self, key: str) -> list[str | None]:
        """Valores de `key` en los vídeos hechos, del más antiguo al más reciente."""
        return [e.get(key) for e in self.entries if e["status"] != "rejected"]

    def recent_clips(self, videos: int = 25) -> list[str]:
        return [clip for e in self.entries[-videos:] for clip in e.get("clips", [])]

    def recent_stories(self, limit: int = 25) -> list[dict[str, str]]:
        """Título y giro de los últimos vídeos, para no repetir el mismo mecanismo con otro disfraz."""
        rows = [{"titulo": e["title"], "giro": e.get("twist", "")} for e in self.entries
                if e["status"] != "rejected" and e.get("title")]
        return rows[-limit:]

    def save(self) -> None:
        write_json(self.path, self.data)

    def add(self, *, video_id: str, source_title: str, topic: str, status: str, youtube_id: str | None = None,
            **details: Any) -> None:
        """`details` guarda lo que da variedad: title, field, style y voice."""
        normalized = normalize_topic(topic)
        self.entries.append({
            "video_hash": sha(video_id),
            "topic_hash": sha(normalized),
            "source_topic_hash": sha(normalize_topic(source_title)),
            "topic": normalized,
            "status": status,  # uploaded | dry_run | rejected
            "youtube_id": youtube_id,
            "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **details,
        })
        write_json(self.path, self.data)
