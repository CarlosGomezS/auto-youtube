"""Reconstruye el detalle de un clip fotograma a fotograma (Real-ESRGAN compacto, licencia BSD-3) y lo deja al tamaño del vídeo. Necesita torch; solo se usa al animar.

    python -m src.sharpen ORIGEN DESTINO MODELO.pth
"""
from __future__ import annotations

import subprocess
import sys
import time

MODEL_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth"
BLEND = 0.65  # el resto es la imagen original: si no, la lana y la piel quedan como de plástico


def main(source: str, target: str, weights: str) -> int:
    import numpy as np
    import torch
    from torch import nn
    from torch.nn import functional

    class Compact(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            layers: list[nn.Module] = [nn.Conv2d(3, 64, 3, 1, 1), nn.PReLU(64)]
            for _ in range(32):
                layers += [nn.Conv2d(64, 64, 3, 1, 1), nn.PReLU(64)]
            self.body = nn.ModuleList([*layers, nn.Conv2d(64, 48, 3, 1, 1)])
            self.shuffle = nn.PixelShuffle(4)

        def forward(self, image):  # noqa: ANN001, ANN202
            x = image
            for layer in self.body:
                x = layer(x)
            return self.shuffle(x) + functional.interpolate(image, scale_factor=4)

    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", source], capture_output=True, text=True, check=True)
    w, h = (int(v) for v in probe.stdout.strip().split(",")[:2])
    scale = 1080 / min(w, h)
    out_w, out_h = round(w * scale / 2) * 2, round(h * scale / 2) * 2
    model = Compact()
    model.load_state_dict(torch.load(weights, weights_only=True, map_location="cpu")["params"])
    model.eval()
    reader = subprocess.Popen(["ffmpeg", "-v", "error", "-i", source, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    writer = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{out_w}x{out_h}", "-r", "24", "-i", "-",
                               "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", target], stdin=subprocess.PIPE)
    count, started = 0, time.time()
    with torch.inference_mode():
        while len(data := reader.stdout.read(w * h * 3)) == w * h * 3:
            image = torch.from_numpy(np.frombuffer(data, np.uint8).copy().reshape(h, w, 3)).permute(2, 0, 1)[None].float() / 255
            size = {"size": (out_h, out_w), "mode": "bicubic", "antialias": True}
            fine = functional.interpolate(model(image), **size)
            mixed = (BLEND * fine + (1 - BLEND) * functional.interpolate(image, **size)).clamp(0, 1)
            writer.stdin.write((mixed[0].permute(1, 2, 0) * 255).round().byte().numpy().tobytes())
            count += 1
    writer.stdin.close()
    print(f"nitidez: {count} fotogramas a {out_w}x{out_h} en {time.time() - started:.0f} s", flush=True)
    return 0 if count and writer.wait() == 0 else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
