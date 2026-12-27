"""Utilidades de FFmpeg y descargas compartidas por la fábrica de vídeo."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

import requests


class MediaError(RuntimeError):
    """Fallo al generar o validar audio o vídeo."""


def run(args: list[str], cwd: Path | None = None, timeout: int = 1800) -> str:
    """Ejecuta un comando sin shell; devuelve stderr, donde FFmpeg escribe sus informes."""
    try:
        done = subprocess.run(args, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=timeout)
    except FileNotFoundError as exc:
        raise MediaError(f"No se encuentra '{args[0]}': instala FFmpeg") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"{args[0]} ha superado {timeout} s") from exc
    if done.returncode:
        raise MediaError(f"{args[0]} ha fallado: {done.stderr[-1500:]}")
    return done.stderr


def ffmpeg(*args: Any, cwd: Path | None = None) -> str:
    return run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)], cwd=cwd)


def probe(path: Path) -> dict[str, Any]:
    done = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                          capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise MediaError(f"Archivo ilegible {path.name}: {done.stderr[-300:]}")
    return json.loads(done.stdout)


def duration(path: Path) -> float:
    return float(probe(path)["format"]["duration"])


def request(method: str, url: str, attempts: int = 4, **kwargs: Any) -> requests.Response:
    """Petición HTTP con espera exponencial ante 429, 5xx y cortes de red."""
    kwargs.setdefault("timeout", 60)
    for attempt in range(attempts):
        last = attempt == attempts - 1
        wait = 2 ** (attempt + 1)
        try:
            response = requests.request(method, url, **kwargs)
            if (response.status_code != 429 and response.status_code < 500) or last:
                response.raise_for_status()
                return response
            if response.status_code == 429:  # piden ir más despacio: se espera lo que digan, no se cambia de archivo
                asked = response.headers.get("Retry-After", "")
                wait = min(int(asked), 120) if asked.isdigit() else 25 * (attempt + 1)
        except (requests.ConnectionError, requests.Timeout):
            if last:
                raise
        time.sleep(wait)
    raise MediaError("sin intentos disponibles")


def download(url: str, target: Path, max_mb: int = 150) -> Path:
    with request("GET", url, stream=True) as response:
        size = 0
        with open(target, "wb") as fh:
            for block in response.iter_content(1 << 20):
                size += len(block)
                if size > max_mb << 20:
                    raise MediaError(f"El clip supera {max_mb} MB")
                fh.write(block)
    return target
