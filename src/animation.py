"""Muñecos animados: del plan de una historia a sus dibujos y a sus clips con movimiento. Se reparte entre varias máquinas de GitHub.

    python -m src.animation repartir PLAN FASE MAQUINAS [SOLO]      -> matriz para GitHub Actions
    python -m src.animation hacer PLAN FASE PARTE MAQUINAS SEMILLA [SOLO]
    python -m src.animation poner GUION.json PLAN.json              pone los clips del plan en el guion
    python -m src.animation retocar CRUDO.mp4 DESTINO.mp4 "3 4 20-32"   lo vuelve a montar sin esos fotogramas (contando desde 0)

El plan está en guiones/animacion/NOMBRE.json. Ver guiones/COMO_SE_ANIMA.md.
    python -m src.animation unavez CRUDO.mp4 DESTINO.mp4 "0-20"      el gesto una sola vez, en 5 segundos, con solo esos fotogramas
    python -m src.animation suavizar CRUDO.mp4 DESTINO.mp4 9       se queda con los 9 primeros, muy lentos y fluidos: el arreglo que mejor queda
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from .sharpen import MODEL_URL

ROOT = Path(__file__).resolve().parent.parent
PHASES = ("reparto", "dibujos", "clips")
CAST = ("Warm handcrafted 3D animated film still. Same type of doll as the reference image: identical art style and proportions, oversized round head, small short body, "
        "very large round glossy eyes, big soft round nose, chubby rosy cheeks, felt skin, wool textures, soft morning light, plain light beige background, vertical composition, "
        "front view, waist up, no text. But a completely different character, with a different face, hair and clothes: ")
SCENE = (" Same warm handcrafted 3D animated film style and same characters as the reference, wool and felt textures, both eyes clearly visible, aligned and looking the same way, "
         "sharp focus on the faces, very high detail, cinematic soft light, {shape} composition, no text.")
MOVE = ("Warm handcrafted 3D animated film, high detail. ", " Expressive faces with small, slow, natural movements. Everyone is silent, lips together. Eyes keep looking the same way. "
        "Hands and arms stay still. Nothing new appears. Consistent characters, static camera.")
SIZE = {"vertical": (704, 1280), "horizontal": (1280, 704)}  # el tamaño para el que está hecho el modelo: por debajo, ojos, bocas y manos se deforman
HF = "https://huggingface.co"
DRAW = {"klein.gguf": f"{HF}/unsloth/FLUX.2-klein-4B-GGUF/resolve/main/flux-2-klein-4b-Q4_K_M.gguf",
        "vae.safetensors": f"{HF}/Comfy-Org/vae-text-encorder-for-flux-klein-4b/resolve/main/split_files/vae/flux2-vae.safetensors",
        "qwen.gguf": f"{HF}/unsloth/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf"}
ANIMATE = {"wan.gguf": f"{HF}/hum-ma/Wan2.2-TI2V-5B-Turbo-GGUF/resolve/main/Wan2_2-TI2V-5B-Turbo-Q4_K_M.gguf",
           "umt5.gguf": f"{HF}/city96/umt5-xxl-encoder-gguf/resolve/main/umt5-xxl-encoder-Q5_K_M.gguf",
           "vae.safetensors": f"{HF}/QuantStack/Wan2.2-TI2V-5B-GGUF/resolve/main/VAE/Wan2.2_VAE.safetensors",
           "tae.safetensors": "https://raw.githubusercontent.com/madebyollin/taehv/main/safetensors/taew2_2.safetensors"}  # el normal tarda horas sin tarjeta gráfica


def problems(plan: dict[str, Any]) -> list[str]:
    """Lo que impediría dibujar la historia. Vacío si está bien."""
    errors = []
    if not re.fullmatch(r"[a-z0-9-]+", plan.get("nombre") or ""):
        errors.append("nombre: solo minúsculas, números y guiones")
    if plan.get("formato") not in ("vertical", "horizontal"):
        errors.append("formato debe ser vertical u horizontal")
    cast = plan.get("personajes") or {}
    errors += [f"personaje mal escrito: {n}" for n, text in cast.items() if not re.fullmatch(r"[a-z0-9]+", n) or len(text) < 40]
    errors += [f"modelo desconocido: {m}" for m in (plan.get("modelo") or {}).values() if not (ROOT / "assets" / "personajes" / f"{m}.png").exists()]
    if not plan.get("escenas"):
        errors.append("faltan las escenas")
    cover = plan.get("portada") or {}
    if cover and (len(cover.get("dibujo") or "") < 20 or any(n not in cast for n in cover.get("quien", []))):
        errors.append("portada: falta el dibujo o hay alguien que no está en personajes")
    last = 0
    for i, scene in enumerate(plan.get("escenas") or [], 1):
        errors += [f"escena {i}: {n} no está en personajes" for n in scene.get("quien", []) if n not in cast]
        errors += [f"escena {i}: falta {k}" for k in ("dibujo", "movimiento") if len(scene.get(k) or "") < 20]
        upto = scene.get("hasta", last + 1)
        if upto <= last:
            errors.append(f"escena {i}: «hasta» debe ir creciendo")
        last = upto
    return errors


def items(plan: dict[str, Any], phase: str, only: str = "") -> list[str]:
    names = list(plan["personajes"]) if phase == "reparto" else [f"{i:03d}" for i in range(1, len(plan["escenas"]) + 1)]
    wanted = {w.zfill(3) if w.isdigit() else w for w in only.split()}
    if phase == "dibujos" and plan.get("portada"):
        names.insert(0, "portada")
    return [n for n in names if not wanted or n in wanted]


def share(names: list[str], part: int, machines: int) -> list[str]:
    return names[part::machines]


def fetch(files: dict[str, str], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, url in files.items():
        for attempt in range(8):  # con muchas máquinas a la vez, el servidor pide esperar
            if subprocess.run(["curl", "-sfL", "--retry", "3", "-C", "-", url, "-o", str(folder / name)]).returncode == 0:
                break
            time.sleep(20 * (attempt + 1))
        else:
            raise SystemExit(f"No se ha podido descargar {name}")


def program() -> str:
    found = [p for p in Path("sd").rglob("*") if p.is_file() and p.name in ("sd", "sd-cli")]
    found[0].chmod(0o755)
    os.environ["LD_LIBRARY_PATH"] = str(found[0].parent)
    return str(found[0])


def call(args: list[Any], label: str) -> bool:
    started = time.time()
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, errors="replace")
    print(label, "bien" if done.returncode == 0 else "MAL", round(time.time() - started), "s", flush=True)
    if done.returncode:
        print((done.stdout + done.stderr)[-2500:], flush=True)
    return done.returncode == 0


def draw(plan: dict[str, Any], names: list[str], phase: str, seed: int, cast: Path, out: Path) -> None:
    fetch(DRAW, Path("modelos"))
    shape = "vertical" if phase == "reparto" else plan["formato"]
    w, h = (576, 1024) if shape == "vertical" else (1024, 576)  # más grande tarda el doble y en el clip no se nota
    for name in names:
        if phase == "reparto":
            prompt, refs, target = CAST + plan["personajes"][name], ["-r", ROOT / "assets" / "personajes" / (plan.get("modelo", {}).get(name, "julian") + ".png")], out / f"p-{name}.png"
        else:
            scene = plan["portada"] if name == "portada" else plan["escenas"][int(name) - 1]
            prompt, target = scene["dibujo"] + SCENE.format(shape=shape), out / f"{name}.png"
            refs = [x for n in scene.get("quien", []) for x in ("-r", cast / f"p-{n}.png")]
        call([program(), "--diffusion-model", "modelos/klein.gguf", "--vae", "modelos/vae.safetensors", "--llm", "modelos/qwen.gguf", "-p", prompt, *refs, "--cfg-scale", "1.0",
              "--sampling-method", "euler", "--steps", 4, "-W", w, "-H", h, "--diffusion-fa", "-s", seed, "-o", target, "-t", os.cpu_count()], f"{phase} {name}")


def stretch(source: Path, target: Path, vertical: bool, slow: float = 1.6) -> bool:
    """Ida y vuelta y más lento (a 15 imágenes por segundo, como la animación con muñecos de verdad), al tamaño del vídeo.

    Sin inventar imágenes intermedias: en los parpadeos fundían el párpado con la pupila y el ojo se veía transparente."""
    size = "1080:1920" if vertical else "1920:1080"
    graph = (f"[0:v]split[a][b];[b]reverse[r];[a][r]concat=n=2,setpts={slow}*PTS,fps=30,"
             f"scale={size}:force_original_aspect_ratio=increase:flags=lanczos,crop={size},unsharp=5:5:0.4[v]")
    return call(["ffmpeg", "-v", "error", "-y", "-i", source, "-filter_complex", graph, "-map", "[v]", "-an", "-c:v", "libx264", "-crf", 17, "-preset", "medium",
                 "-pix_fmt", "yuv420p", target], f"alargar {target.stem}")


def retouch(source: Path, target: Path, drop: str) -> bool:
    """Un clip bueno con algún fotograma malo (un párpado a medias, una mano que falla al final) se salva quitándolos."""
    gone = "+".join(f"between(n,{a},{b or a})" for a, _, b in (piece.partition("-") for piece in drop.split()))
    clean = target.with_name(f"{target.stem}_limpio.mp4")
    done = call(["ffmpeg", "-v", "error", "-y", "-i", source, "-vf", f"select='not({gone})',setpts=N/24/TB", "-r", 24, "-c:v", "libx264", "-crf", 10, "-pix_fmt", "yuv420p", clean],
                f"quitar {drop}") and stretch(clean, target, target_size(source))
    clean.unlink(missing_ok=True)
    return done


RIFE = "https://github.com/nihui/rife-ncnn-vulkan/releases/download/20221029/rife-ncnn-vulkan-20221029-ubuntu.zip"


def once(source: Path, target: Path, first: int = 0, last: int = 999, seconds: float = 5.0) -> bool:
    """El gesto una sola vez, de principio a fin y sin volver atrás: se crean las imágenes intermedias (RIFE, licencia MIT) hasta llenar los segundos."""
    tool = Path("modelos/rife/rife-ncnn-vulkan-20221029-ubuntu")
    if not tool.exists():
        fetch({"rife.zip": RIFE}, Path("modelos"))
        subprocess.run(["unzip", "-q", "-o", "modelos/rife.zip", "*/rife-ncnn-vulkan", "*/rife-v4.6/*", "-d", "modelos/rife"], check=True)
        (tool / "rife-ncnn-vulkan").chmod(0o755)
    size, inner = ("1080:1920", "1088:1920") if target_size(source) else ("1920:1080", "1920:1088")  # con 1080 el programa descuadra las imágenes que crea
    with tempfile.TemporaryDirectory() as folder:
        a, b = Path(folder, "a"), Path(folder, "b")
        a.mkdir(), b.mkdir()
        return (call(["ffmpeg", "-v", "error", "-i", source, "-vf", f"select='between(n,{first},{last})',scale={inner}:force_original_aspect_ratio=increase:flags=lanczos,crop={inner}",
                      "-fps_mode", "passthrough", a / "%04d.png"], f"fotogramas {target.stem}")
                and call([tool / "rife-ncnn-vulkan", "-i", a, "-o", b, "-n", round(seconds * 30), "-m", tool / "rife-v4.6", "-g", -1, "-f", "%04d.png"], f"fluidez {target.stem}")
                and call(["ffmpeg", "-v", "error", "-y", "-framerate", 30, "-i", b / "%04d.png", "-vf", f"crop={size},unsharp=5:5:0.4", "-c:v", "libx264", "-crf", 16, "-pix_fmt", "yuv420p", target],
                         f"una vez {target.stem}"))


def smooth(source: Path, target: Path, first: int) -> bool:
    """Los primeros fotogramas de un clip (antes de que abra la boca o parpadee), ida y vuelta en unos 3,5 segundos y fluidos.

    Aquí sí se crean imágenes intermedias: con un movimiento tan pequeño no se nota, siempre que no haya un parpadeo dentro."""
    vertical = target_size(source)
    size = "1080:1920" if vertical else "1920:1080"
    slow = max(1.6, 3.5 * 24 / (2 * first))
    graph = (f"[0:v]select='lt(n,{first})',setpts=N/24/TB,split[a][b];[b]reverse[r];[a][r]concat=n=2,setpts={slow:.2f}*PTS,"
             f"minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1,scale={size}:force_original_aspect_ratio=increase:flags=lanczos,crop={size}[v]")
    return call(["ffmpeg", "-v", "error", "-y", "-i", source, "-filter_complex", graph, "-map", "[v]", "-an", "-c:v", "libx264", "-crf", 17, "-pix_fmt", "yuv420p", target],
                f"suavizar {target.stem}")


def target_size(source: Path) -> bool:
    """Si el clip es vertical."""
    width, height = (int(v) for v in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(source)],
                                                    capture_output=True, text=True, check=True).stdout.strip().split(",")[:2])
    return height > width


def animate(plan: dict[str, Any], names: list[str], seed: int, drawings: Path, out: Path) -> None:
    fetch({**ANIMATE, "nitidez.pth": MODEL_URL}, Path("modelos"))
    vertical = plan["formato"] == "vertical"
    w, h = SIZE[plan["formato"]]
    frames = int(plan.get("fotogramas") or (33 if vertical else 25))  # lo que ocupa un gesto entero; con más, tarda el triple y aparecen fallos
    for name in names:
        start, raw = Path("inicio.png"), Path("clip.avi")
        raw.unlink(missing_ok=True)
        if not call(["ffmpeg", "-v", "error", "-y", "-i", drawings / f"{name}.png", "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", start], f"preparar {name}"):
            continue
        scene = plan["escenas"][int(name) - 1]
        prompt = MOVE[0] + scene["movimiento"] + (MOVE[1].replace("Hands and arms stay still. ", "") if scene.get("manos") else MOVE[1])
        if call([program(), "-M", "vid_gen", "--diffusion-model", "modelos/wan.gguf", "--vae", "modelos/vae.safetensors", "--tae", "modelos/tae.safetensors",
                 "--t5xxl", "modelos/umt5.gguf", "-p", prompt, "-i", start, "--cfg-scale", "1.0", "--sampling-method", "euler", "--steps", 4, "--flow-shift", "5.0",
                 "-W", w, "-H", h, "--video-frames", frames, "--fps", 24, "-s", seed, "-t", os.cpu_count(), "--diffusion-fa", "--vae-tiling", "-o", raw], f"clip {name}"):
            clean = out / f"{name}-crudo.mp4"  # se guarda por si hay que retocarlo
            if not call([sys.executable, "-m", "src.sharpen", raw, clean, "modelos/nitidez.pth"], f"nitidez {name}"):
                call(["ffmpeg", "-v", "error", "-y", "-i", raw, "-c:v", "libx264", "-crf", 12, "-pix_fmt", "yuv420p", clean], f"crudo {name}")
            if not once(clean, out / f"{name}.mp4"):
                stretch(clean, out / f"{name}.mp4", vertical, max(1.6, 40 / frames))


def place(script: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    """Cada frase del guion, con el clip de su escena. «hasta» es la última frase que cubre la escena; sin él, una escena por frase."""
    rows = [s for s in script["scenes"]] if "scenes" in script else [(c, i) for c in script["chapters"] for i in range(len(c["paragraphs"]))]
    clips: list[str] = []
    for i, scene in enumerate(plan["escenas"], 1):
        upto = scene.get("hasta", len(clips) + 1)
        clips += [f"d:clips-{plan['nombre']}/{i:03d}.mp4"] * (upto - len(clips))
    if plan.get("portada"):
        script["cover"] = f"d:dibujos-{plan['nombre']}/portada.png"
    if len(clips) != len(rows):
        raise SystemExit(f"El plan cubre {len(clips)} frases y el guion tiene {len(rows)}")
    if "scenes" in script:
        for row, clip in zip(rows, clips):
            row["clips"] = [clip]
    else:
        for chapter in script["chapters"]:
            size = len(chapter["paragraphs"])
            chapter["clips"], clips = [[c] for c in clips[:size]], clips[size:]
    return script


def main(args: list[str]) -> int:
    if args[0] == "unavez":
        first, _, last = (args[3] if len(args) > 3 else "0-999").partition("-")
        return 0 if once(Path(args[1]), Path(args[2]), int(first), int(last or 999)) else 1
    if args[0] == "suavizar":
        return 0 if smooth(Path(args[1]), Path(args[2]), int(args[3])) else 1
    if args[0] == "retocar":
        return 0 if retouch(Path(args[1]), Path(args[2]), args[3]) else 1
    command, path = args[0], Path(args[2] if args[0] == "poner" else args[1])
    plan = json.loads(path.read_text(encoding="utf-8"))
    errors = problems(plan)
    if errors:
        print("\n".join(errors))
        return 1
    if command == "poner":
        target = Path(args[1])
        script = place(json.loads(target.read_text(encoding="utf-8")), plan)
        target.write_text(json.dumps(script, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("Clips puestos en", target.name)
        return 0
    phase, only = args[2], args[-1] if len(args) == (5 if command == "repartir" else 7) else ""
    if phase not in PHASES:
        return 2
    names = items(plan, phase, only)
    if command == "repartir":
        print(json.dumps(list(range(min(int(args[3]), len(names))))))
        return 0
    part, machines, seed = int(args[3]), min(int(args[4]), len(names)), int(args[5])
    mine, out = share(names, part, machines), Path("hecho")
    out.mkdir(exist_ok=True)
    draw(plan, mine, phase, seed, Path("anterior"), out) if phase != "clips" else animate(plan, mine, seed, Path("anterior"), out)
    return 0 if any(out.iterdir()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
