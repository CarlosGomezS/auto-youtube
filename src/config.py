"""Carga y valida config.yaml. Las variables de entorno tienen prioridad."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent

# variable de entorno -> ruta dentro de config.yaml
ENV_OVERRIDES = {
    "VIDEO_FORMAT": ("content", "format"),
    "PRIVACY_STATUS": ("upload", "privacy_status"),
    "TTS_PROVIDER": ("voice", "provider"),
    "VISUAL_PROVIDER": ("visuals", "provider"),
    "SCRIPT_PROVIDER": ("script", "provider"),
}

CHOICES = {
    ("content", "theme"): {"emotivo", "enigmas", "reales", "mente", "dormir", "misterios", "documental"},
    ("subtitles", "animation"): {"pop", "fade"},
    ("render", "grade"): {"none", "warm", "night"},
    ("content", "format"): {"short", "long"},
    ("upload", "privacy_status"): {"private", "unlisted", "public"},
    ("script", "provider"): {"gemini", "claude"},
    ("voice", "provider"): {"edge", "openai", "elevenlabs", "offline"},
    ("visuals", "provider"): {"pexels", "pixabay", "offline"},
    ("outliers", "source_duration"): {"any", "short", "medium", "long"},
}


class ConfigError(ValueError):
    """config.yaml contiene un valor no válido."""


def parse_dry_run(value: Any) -> bool:
    """Solo un 'false' explícito desactiva el modo seguro; ante la duda, no se sube."""
    return str(value).strip().lower() not in {"false", "0", "no", "off"}


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    if not isinstance(cfg, dict):
        raise ConfigError(f"{path} está vacío o no es un YAML válido")

    form = os.environ.get("VIDEO_FORMAT", "").strip() or cfg.get("content", {}).get("format")
    merge(cfg, (cfg.pop("profiles", None) or {}).get(form) or {})
    for env, (section, key) in ENV_OVERRIDES.items():
        value = os.environ.get(env, "").strip()
        if value:
            cfg.setdefault(section, {})[key] = value
    cfg["dry_run"] = parse_dry_run(os.environ.get("DRY_RUN", "").strip() or cfg.get("dry_run", True))
    validate(cfg)
    return cfg


def merge(base: dict[str, Any], changes: dict[str, Any]) -> None:
    """Aplica encima de `base` los ajustes propios de un formato."""
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            merge(base[key], value)
        else:
            base[key] = value


def apply_theme(cfg: dict[str, Any], theme: str) -> None:
    """Fija el tipo de vídeo y sus ajustes propios (palabras clave, voz, ritmo...)."""
    cfg["content"]["theme"] = theme
    merge(cfg, (cfg.get("theme_settings") or {}).get(theme) or {})
    validate(cfg)


def validate(cfg: dict[str, Any]) -> None:
    for section in ("content", "outliers", "trends", "script", "voice", "visuals", "subtitles",
                    "music", "render", "upload", "quota", "state"):
        if not isinstance(cfg.get(section), dict):
            raise ConfigError(f"Falta la sección '{section}' en config.yaml")
    for (section, key), allowed in CHOICES.items():
        if cfg[section].get(key) not in allowed:
            raise ConfigError(f"{section}.{key} debe ser uno de {sorted(allowed)}, no {cfg[section].get(key)!r}")
    if not cfg["content"].get("keywords") and not cfg["outliers"].get("seed_channels"):
        raise ConfigError("Indica al menos una palabra clave en content.keywords")
    days_min, days_max = cfg["outliers"]["min_age_days"], cfg["outliers"]["max_age_days"]
    if not 0 <= days_min < days_max:
        raise ConfigError("outliers.min_age_days debe ser menor que outliers.max_age_days")
    if cfg["content"]["format"] == "short" and cfg["content"]["target_seconds"]["short"] >= 60:
        raise ConfigError("content.target_seconds.short debe ser menor de 60")


def video_size(cfg: dict[str, Any]) -> tuple[int, int]:
    return (1080, 1920) if cfg["content"]["format"] == "short" else (1920, 1080)


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Falta la variable de entorno {name} (en GitHub: Settings > Secrets and variables > Actions)")
    return value
