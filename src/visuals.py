"""Adaptadores de B-roll: Pixabay, Pexels y un modo sin red."""
from __future__ import annotations

import colorsys
import logging
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import requests

from .config import require_env
from .media import MediaError, download, ffmpeg, request

log = logging.getLogger("visuales")

OWN = "https://raw.githubusercontent.com/CarlosGomezS/auto-youtube"
MAX_CLIP_BYTES = 80_000_000  # los 4K largos pesan demasiado para usar 3 segundos


@dataclass(frozen=True)
class Asset:
    uid: str
    url: str
    kind: str  # video | image
    author: str
    page: str
    tags: str = ""
    thumb: str = ""
    backup: str = ""  # la misma foto en el otro servidor, por si el primero no la da


class VisualProvider(Protocol):
    def search(self, query: str, portrait: bool) -> list[Asset]: ...


def pick_file(files: list[dict[str, Any]], portrait: bool) -> dict[str, Any] | None:
    """El archivo más pequeño que llene la pantalla sin ampliarse; si ninguno llega, el mayor."""
    width, height = (1080, 1920) if portrait else (1920, 1080)
    files = [f for f in files if f.get("width") and f.get("height") and (f.get("size") or 0) <= MAX_CLIP_BYTES]
    if not files:
        return None
    enough = [f for f in files if f["width"] >= width and f["height"] >= height]
    return min(enough, key=lambda f: f["width"] * f["height"]) if enough else max(files, key=lambda f: f["width"] * f["height"])


class Pexels:
    def __init__(self) -> None:
        self.headers = {"Authorization": require_env("PEXELS_API_KEY")}

    def _get(self, url: str, query: str, portrait: bool) -> dict[str, Any]:
        return request("GET", url, headers=self.headers, params={
            "query": query, "per_page": 15, "orientation": "portrait" if portrait else "landscape"}).json()

    def search(self, query: str, portrait: bool) -> list[Asset]:
        assets = []
        for video in self._get("https://api.pexels.com/videos/search", query, portrait).get("videos", []):
            best = pick_file([f for f in video["video_files"] if f.get("file_type") == "video/mp4"], portrait)
            if best and video["duration"] >= 3:
                assets.append(Asset(f"pexels-v{video['id']}", best["link"], "video", video["user"]["name"], video["url"]))
        if len(assets) < 3:
            for photo in self._get("https://api.pexels.com/v1/search", query, portrait).get("photos", []):
                assets.append(Asset(f"pexels-i{photo['id']}", photo["src"]["large2x"], "image",
                                    photo["photographer"], photo["url"]))
        return assets


UNREAL = re.compile(r"\b(green.?screens?|chroma.?key|cartoons?|3d|animations?|animated|anime|manga|illustrations?|illustrated|renders?|rendering|cgi|"
                    r"clip.?art|vectors?|drawings?|fantasy|robots?|emojis?|smileys?|mockups?|templates?|abstract|superhero|horror|halloween|zombies?|"
                    r"ai.generated|digital.art|artwork|graphics?|toys?|figurines?|zodiac|astrology)\b", re.I)


def is_real(hit: dict[str, Any]) -> bool:
    """Solo imágenes reales: ni dibujos, ni muñecos 3D, ni pantallas verdes, ni hechas con IA."""
    return not hit.get("isAiGenerated") and not UNREAL.search(hit.get("tags", ""))


def spare_url(hit: dict[str, Any]) -> str:
    preview = hit.get("previewURL") or ""
    return preview.replace("_150.", "_1280.") if "_150." in preview else ""


def relevance(query: str, tags: str) -> int:
    """Cuántas palabras de la búsqueda aparecen en las etiquetas del clip (sin contar plurales)."""
    def stems(text: str) -> set[str]:
        return {w.rstrip("s") for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2}
    return len(stems(query) & stems(tags))


class Pixabay:
    def __init__(self) -> None:
        self.key = require_env("PIXABAY_API_KEY")

    def _get(self, url: str, query: str, **extra: Any) -> list[dict[str, Any]]:
        params = {"key": self.key, "q": query[:100], "per_page": 50, "safesearch": "true", **extra}
        params |= {} if "image_type" in extra or "id" in extra else {"video_type": "film"}
        return [h for h in request("GET", url, params=params).json().get("hits", []) if is_real(h)]

    def by_id(self, name: str) -> Asset | None:
        """Un plano concreto, elegido a mano: v123 (vídeo), i123 (foto) o d:rama/archivo (dibujo o clip propio, guardado en una rama de este repo)."""
        if name.startswith("d:"):
            return Asset(f"propio-{name[2:].replace('/', '-').rsplit('.', 1)[0]}", f"{OWN}/{name[2:]}", "video" if name.endswith(".mp4") else "image", "", "", "dibujo propio")
        for hit in request("GET", f"https://pixabay.com/api/{'videos/' if name[0] == 'v' else ''}", params={"key": self.key, "id": name[1:]}).json().get("hits", []):
            if name[0] == "i":
                return Asset(f"pixabay-{name}", hit["largeImageURL"], "image", hit["user"], hit["pageURL"], hit.get("tags", ""), backup=spare_url(hit))
            best = pick_file([f for f in hit["videos"].values() if f.get("url")], False)
            return Asset(f"pixabay-{name}", best["url"], "video", hit["user"], hit["pageURL"], hit.get("tags", "")) if best else None
        return None

    def search(self, query: str, portrait: bool) -> list[Asset]:
        assets, vertical = [], {}
        for hit in self._get("https://pixabay.com/api/videos/", query):
            best = pick_file([f for f in hit["videos"].values() if f.get("url")], portrait)  # 'large' puede venir vacío
            if best and hit["duration"] >= 3:
                assets.append(Asset(f"pixabay-v{hit['id']}", best["url"], "video", hit["user"], hit["pageURL"],
                                    hit.get("tags", ""), best.get("thumbnail") or ""))
                vertical[assets[-1].uid] = best["height"] > best["width"]
        # Primero los que de verdad tratan de lo que se busca; a igualdad, los verticales si el vídeo lo es.
        assets.sort(key=lambda a: (-relevance(query, a.tags), portrait and not vertical[a.uid]))
        needed = min(2, len(query.split()))
        loose = [a for a in assets if relevance(query, a.tags) < needed]
        assets = [a for a in assets if relevance(query, a.tags) >= needed]
        if len(assets) < 3:
            for hit in self._get("https://pixabay.com/api/", query, image_type="photo",
                                 orientation="vertical" if portrait else "horizontal"):
                assets.append(Asset(f"pixabay-i{hit['id']}", hit["largeImageURL"], "image", hit["user"], hit["pageURL"],
                                    hit.get("tags", ""), hit.get("webformatURL") or "", spare_url(hit)))
        return assets + loose[:3]  # antes una foto que encaje que un vídeo que no

    def photos(self, query: str) -> list[Asset]:
        """Fotos apaisadas y grandes, para la miniatura."""
        return [Asset(f"pixabay-i{h['id']}", h["largeImageURL"], "image", h["user"], h["pageURL"], h.get("tags", ""), h.get("webformatURL") or "")
                for h in self._get("https://pixabay.com/api/", query, image_type="photo", orientation="horizontal", min_width=1280)]


class Offline:
    def search(self, query: str, portrait: bool) -> list[Asset]:
        return []


PROVIDERS = {"pexels": Pexels, "pixabay": Pixabay, "offline": Offline}


def only_own(source: Path, clips: list[str]) -> None:
    """En una historia de muñecos, si un clip suyo no llega, se para todo: antes ningún vídeo que uno con una foto en medio."""
    if clips and all(c.startswith("d:") for c in clips) and not source.name.startswith("propio"):
        raise RuntimeError(f"No se ha podido usar {clips[0]}: el vídeo no se hace para no poner otra imagen en su lugar")


def own_cover(script: dict[str, Any], workdir: Path) -> Path | None:
    """El dibujo de la portada, si la historia trae uno. Si no se puede descargar, el vídeo sale con la portada de siempre."""
    if not script.get("cover"):
        return None
    try:
        return download(f"{OWN}/{script['cover'][2:]}", workdir / "portada_dibujo.png")
    except Exception as exc:  # noqa: BLE001
        log.warning("Dibujo de la portada sin descargar: %s", str(exc)[-150:])
        return None


def make_background(target: Path, size: tuple[int, int], seed: str) -> Path:
    """Fondo degradado propio, para cuando no hay ningún clip disponible."""
    rng = random.Random(seed)
    hue = rng.random()
    colors = ["0x" + "".join(f"{int(c * 255):02x}" for c in colorsys.hsv_to_rgb((hue + shift) % 1, 0.7, value))
              for shift, value in ((0, 0.55), (0.12, 0.2))]
    ffmpeg("-f", "lavfi", "-i", f"gradients=s={size[0]}x{size[1]}:c0={colors[0]}:c1={colors[1]}:x0=0:y0=0:"
           f"x1={size[0]}:y1={size[1]}:d=1", "-frames:v", 1, target)
    return target


class VisualLibrary:
    """Entrega planos sin repetir clip y anota la autoría."""

    def __init__(self, opts: dict[str, Any], size: tuple[int, int], workdir: Path, provider: VisualProvider | None = None):
        self.size, self.workdir = size, workdir
        self.fallback_query = opts["fallback_query"]
        self.provider = provider or PROVIDERS[opts["provider"]]()
        self.cache: dict[str, list[Asset]] = {}
        self.used: set[str] = set(opts.get("avoid") or [])  # clips de vídeos anteriores
        self.chosen: dict[int, list[Asset]] = {}  # planos ya revisados para cada escena
        self.spare: dict[int, list[Asset]] = {}   # y los que se pueden tomar de la frase vecina
        self.recent: list[str] = []               # últimos planos puestos, para no repetirlos seguidos
        self.credits: dict[str, str] = {}
        self.generated = 0

    def _search(self, query: str) -> list[Asset]:
        if query not in self.cache:
            try:
                self.cache[query] = self.provider.search(query, self.size[1] > self.size[0])
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code in (400, 401, 403):
                    raise MediaError("El banco de vídeos rechaza la clave de API") from exc
                log.warning("Búsqueda '%s' fallida: %s", query, exc)
                self.cache[query] = []
            except requests.RequestException as exc:
                log.warning("Búsqueda '%s' fallida: %s", query, exc)
                self.cache[query] = []
        return self.cache[query]

    def available(self, query: str) -> list[Asset]:
        return [a for a in self._search(query) if a.uid not in self.used]

    def _options(self, query: str, scene: int | None) -> Any:
        yield self.chosen.get(scene, self.spare.get(scene, [])) if scene is not None else []
        if scene is not None and len(self.chosen) >= 5:  # antes repetir más tarde un plano ya revisado que poner uno sin mirar
            pool = [a for i in sorted(self.chosen, key=lambda i: abs(i - scene)) for a in self.chosen[i]]
            yield from self._again([a for a in self.chosen.get(scene, []) if a.uid in self.used], 0)
            yield from self._again(pool, 25)
        for candidate in (query, " ".join(query.split()[:2]), self.fallback_query):
            yield self._search(candidate)

    def _again(self, assets: list[Asset], gap: int) -> Any:
        """Planos ya usados que se pueden volver a poner: ninguno de los `gap` últimos."""
        for asset in assets:
            if asset.uid not in self.recent[-gap:] or not gap:
                self.used.discard(asset.uid)
                yield [asset]

    def get(self, query: str, index: int, scene: int | None = None) -> tuple[Path, str]:
        """(archivo, 'video' o 'image') para el plano `index`."""
        for options in self._options(query, scene):
            for asset in options:
                if asset.uid in self.used:
                    continue
                self.used.add(asset.uid)
                self.recent.append(asset.uid)
                target = self.workdir / f"{'propio' if asset.uid.startswith('propio') else 'clip'}_{index:03d}{'.mp4' if asset.kind == 'video' else '.jpg'}"
                try:
                    try:
                        download(asset.url, target)
                    except (requests.RequestException, MediaError):
                        if not asset.backup:
                            raise
                        download(asset.backup, target)
                except (requests.RequestException, MediaError) as exc:
                    log.warning("Descarga fallida de %s: %s", asset.uid, exc)
                    continue
                if asset.page:
                    self.credits[asset.uid] = f"{asset.author} ({asset.page})"
                return target, "image" if asset.kind == "image" else "video"
        self.generated += 1
        return make_background(self.workdir / f"clip_{index:03d}.png", self.size, f"{query}{index}"), "image"
