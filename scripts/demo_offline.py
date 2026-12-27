"""Monta un vídeo de prueba sin claves ni internet (tono en vez de voz y fondos degradados).

    python scripts/demo_offline.py [short|long]
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCENES = [
    ("En 1908, el cielo de Siberia se partió en dos.", "siberian forest"),
    ("Una explosión arrasó dos mil kilómetros cuadrados de bosque.", "fallen trees"),
    ("Lo más raro: nadie encontró un cráter.", "empty landscape"),
    ("La explicación más aceptada es un asteroide que estalló en el aire.", "asteroid space"),
    ("¿Y si hubiera llegado unas horas después?", "city night"),
]


def main() -> int:
    os.environ.update(VIDEO_FORMAT=sys.argv[1] if len(sys.argv) > 1 else "short",
                      TTS_PROVIDER="offline", VISUAL_PROVIDER="offline")
    from src.config import load_config
    from src.logging_utils import setup_logging
    from src.video_builder import build_video
    setup_logging()
    script = {"scenes": [{"narration": n, "visual_query": q} for n, q in SCENES], "thumbnail_text": "NO HUBO CRÁTER"}
    with tempfile.TemporaryDirectory() as tmp:
        result = build_video(script, load_config(), ROOT / "output", Path(tmp))
    print(f"Vídeo de prueba: {result.video} ({result.seconds:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
