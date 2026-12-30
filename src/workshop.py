"""El taller: historias escritas a mano (por Claude, cada noche) que van antes que las que inventa Gemini.

    python -m src.workshop faltan                       cuántas hay que escribir para hoy
    python -m src.workshop resultados                   qué ha funcionado, con cifras y apuestas
    python -m src.workshop montar borrador.txt          borrador -> guiones/*.json, sin imágenes
    python -m src.workshop pedir CARPETA guion.json...   escribe las búsquedas de imágenes
    python -m src.workshop poner guion.json candidatos.json elecciones.txt
    python -m src.workshop comprobar                    revisa todo lo que está sin usar
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import ROOT
from .novel_script import repeated
from .script_generator import missing_accents, validate_script

LONG, SHORT = ROOT / "guiones", ROOT / "guiones" / "cortos"
PAUSES = {"": "", "s": "short", "l": "long"}
BANNED = {"v564"}  # vídeos que a mitad enseñan letreros en inglés u otra cosa que en la miniatura no se ve
NEEDED = ("topic", "original_angle", "title_variants", "title", "description", "tags", "thumbnail_text", "field", "style")


def units(script: dict[str, Any]) -> list[tuple[str, str]]:
    """(texto, búsqueda) de cada plano, en orden."""
    if "chapters" in script:
        return [(t, q) for c in script["chapters"] for t, q in zip(c["paragraphs"], c["visual_queries"])]
    return [(s["narration"], s["visual_query"]) for s in script["scenes"]]


def clips_of(script: dict[str, Any]) -> list[list[str]]:
    if "chapters" in script:
        return [n for c in script["chapters"] for n in c.get("clips", [])]
    return [s.get("clips") or [] for s in script["scenes"]]


def check(script: dict[str, Any], form: str) -> list[str]:
    """Lo que impediría hacer el vídeo, o lo haría mal. Vacío si está bien."""
    try:
        errors = [f"falta {k}" for k in NEEDED if not script.get(k)]
        if errors:
            return errors
        rows = units(script)
        texts = [t for t, _ in rows]
        base = {"suitable": True, "unsuitable_reason": "", "fiction": True, "thumbnail_prompt": "", "analysis": dict.fromkeys(("why_it_worked", "curiosity_gap", "pacing", "title_structure"), ""),
                **{k: script[k] for k in ("topic", "original_angle", "title_variants", "title", "description", "tags", "thumbnail_text")},
                "scenes": [{"narration": t, "visual_query": q} for t, q in rows]}
        low, high = (80, 155) if form == "short" else (2300, 5600)
        errors = validate_script(base, min_words=low, max_words=high, spanish=form == "short")
        if script.get("fiction") is not True:
            errors.append("fiction debe ser true")
        if form == "long":
            errors += [f"falta {k}" for k in ("world", "protagonist_look", "thumbnail_query", "footer") if not script.get(k)]
            errors += [f"frase de más de 48 palabras: {t[:60]}" for t in texts if len(t.split()) > 48]
            errors += [f"frase repetida: {t[:80]}" for t in repeated(texts)]
            if any(not c.get("summary") or len(c["paragraphs"]) != len(c["visual_queries"]) or len(c["paragraphs"]) != len(c["pauses"]) for c in script["chapters"]):
                errors.append("un capítulo no tiene resumen, o le faltan búsquedas o pausas")
            wrong = missing_accents(" ".join([*script["title_variants"], *texts]))
            errors += [f"faltan tildes: {', '.join(wrong)}"] if wrong else []
        chosen = clips_of(script)
        if any(chosen) and (len(chosen) != len(rows) or not all(chosen)):  # o todas, o ninguna: si no, se descolocarían
            errors.append("hay planos sin imagen elegida")
        errors += [f"identificador de imagen raro: {n}" for g in chosen for n in g if not re.fullmatch(r"[vi]\d+|d:[a-z0-9-]+/[a-z0-9-]+\.(png|mp4)", n)]
        if script.get("cover") and not re.fullmatch(r"d:[a-z0-9-]+/[a-z0-9-]+\.png", script["cover"]):
            errors.append("cover debe ser el dibujo de la portada: d:dibujos-NOMBRE/portada.png")
        errors += [f"imagen descartada, no se puede usar: {n}" for g in chosen for n in g if n in BANNED]
        return errors
    except (KeyError, TypeError, AttributeError) as exc:
        return [f"mal formado: {exc!r}"]


def advice(script: dict[str, Any], form: str) -> list[str]:
    """No impide hacer el vídeo, pero conviene arreglarlo."""
    chosen, notes, last = clips_of(script), [], {}
    if not any(chosen):
        notes.append("sin imágenes elegidas: las pondrá el programa")
    for i, group in enumerate(chosen):
        for n in group:
            if n in last and i - last[n] < (10 if form == "long" else 99):
                notes.append(f"la imagen {n} se repite en los planos {last[n] + 1} y {i + 1}")
            last[n] = i
    if not script.get("apuesta"):
        notes.append("falta la apuesta: por qué creemos que va a funcionar")
    if form == "long" and len(script["chapters"]) != 10:
        notes.append(f"tiene {len(script['chapters'])} capítulos en vez de 10")
    return notes


def build(text: str) -> tuple[str, dict[str, Any]]:
    """Borrador en texto -> (corto | largo, guion). Ver guiones/COMO_SE_ESCRIBEN.md."""
    head, body = re.split(r"^---\s*$", text.strip(), maxsplit=1, flags=re.M)
    meta = {k.strip(): v.strip().replace("\\n", "\n") for k, v in (line.split(":", 1) for line in head.strip().splitlines() if line.strip())}
    titles = [t.strip() for t in meta.pop("titulos").split("|")]
    script: dict[str, Any] = {"suitable": True, "unsuitable_reason": "", "fiction": True, "topic": meta["tema"], "original_angle": meta["angulo"], "title_variants": titles,
                              "title": titles[0], "description": meta["descripcion"], "tags": [t.strip() for t in meta["etiquetas"].split(",")],
                              "thumbnail_prompt": "", "thumbnail_text": meta["miniatura"], "field": meta["campo"], "style": meta["estilo"], **({"apuesta": meta["apuesta"]} if meta.get("apuesta") else {})}
    lines = [line.strip() for line in body.strip().splitlines() if line.strip()]
    if not lines[0].startswith("#"):
        script["scenes"] = [{"narration": t.strip(), "visual_query": q.strip()} for t, q in (line.split("|")[:2] for line in lines)]
        return "short", script
    script |= {"thumbnail_query": meta["busqueda_miniatura"], "protagonist_look": meta["aspecto"], "world": meta["mundo"],
               "footer": "Relato de ficción. Guion, voz y algunas imágenes creados con ayuda de inteligencia artificial.", "chapters": []}
    for line in lines:
        if line.startswith("#"):
            title, summary = line.lstrip("# ").split("|")
            script["chapters"].append({"title": title.strip(), "summary": summary.strip(), "paragraphs": [], "visual_queries": [], "pauses": []})
            continue
        said, query, *pause = line.split("|")
        chapter = script["chapters"][-1]
        chapter["paragraphs"].append(said.strip())
        chapter["visual_queries"].append(query.strip())
        chapter["pauses"].append(PAUSES[pause[0].strip() if pause else ""])
    return "long", script


def place(script: dict[str, Any], stem: str, found: dict[str, list[str]], choices: str) -> dict[str, Any]:
    """Elecciones «12:3» o «12:3,1» (candidatas del plano 12), «12:30.4» (la 4 del plano 30) o «12:=v123»; separadas por ; o saltos de línea."""
    chosen = clips_of(script)
    total = len(units(script))
    chosen += [[] for _ in range(total - len(chosen))]
    for item in filter(None, re.split(r"[;\s]+", choices)):
        number, picks = item.split(":")
        group = []
        for pick in picks.split(","):
            scene, _, index = pick.rpartition(".")
            group.append(pick[1:] if pick.startswith("=") else found[f"{stem}-{scene or number}"][int(index) - 1])
        chosen[int(number) - 1] = group
    if "scenes" in script:
        for scene, group in zip(script["scenes"], chosen):
            scene["clips"] = group
    else:
        for chapter in script["chapters"]:
            size = len(chapter["paragraphs"])
            chapter["clips"], chosen = chosen[:size], chosen[size:]
    return script


def _read(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _save(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def unused(form: str) -> list[Path]:
    from . import changes, planner
    entries = changes.apply(_read(planner.STATE[form])["entries"])
    titles = {e.get("title") for e in entries if e["status"] != "rejected" and not e.get("cancelled")}
    # Un largo puede cambiar de título solo: también cuentan sus otras variantes.
    titles |= {t for e in entries if not e.get("cancelled") for t in e.get("titulos") or []}
    return [p for p in sorted((SHORT if form == "short" else LONG).glob("*.json")) if _read(p)["title"] not in titles]


def missing() -> dict[str, int]:
    """Cuántos hay que escribir para que hoy no haga falta Gemini: los del día, menos los ya hechos y los que esperan."""
    from . import planner, settings
    decided, now = settings.load(), datetime.now(planner.LOCAL)
    if decided["paused"]:
        return {"long": 0, "short": 0}
    result = {}
    for form in ("long", "short"):
        good = [p for p in unused(form) if not check(_read(p), form)]
        result[form] = max(0, settings.per_day(decided, form) - planner.made_today(_read(planner.STATE[form])["entries"], now) - len(good))
    return result


def results() -> str:
    """Todo lo que se sabe de cada vídeo propio, y los largos ajenos que han triunfado en canales pequeños."""
    from . import learning
    panel = ROOT / "state" / "panel.json"  # se refresca varias veces al día; rendimiento.json, una
    fresh = _read(panel).get("videos", []) if panel.exists() else []
    out = [f"Datos del {_read(panel).get('fecha', '')}"] if fresh else []
    for form, name in (("short", "CORTOS"), ("long", "LARGOS")):
        rows = [r for r in ([v for v in fresh if v.get("form") == form] or learning.load(form)) if any(n.get("views") for n in r["networks"].values())]
        out.append(f"\n# {name} (nota: 0 = lo normal del canal, +0,7 = el doble, -0,7 = la mitad)")
        for r in sorted(rows, key=lambda r: -sum(n.get("views") or 0 for n in r["networks"].values())):
            seen, kept = {n: x.get("views") for n, x in r["networks"].items()}, r.get("retencion") or {}
            tube = r["networks"].get("youtube") or {}
            out.append(f"\n## {r['title']}\nnota {r['score']} · {round(tube.get('days') or 0, 1)} días · visitas {seen} · me gusta {tube.get('likes')} · comentarios {tube.get('comments')}")
            if kept:
                out.append("aguante: " + ", ".join(f"{k} {v}" for k, v in kept.items() if k != "curva"))
            out.append("rasgos: " + ", ".join(f"{k}: {v}" for k, v in (r.get("rasgos") or {}).items()))
            out.append(f"apuesta: {r.get('apuesta') or '(sin apuesta escrita)'}\ntexto: {r['text'][:600]}")
        out.append("\nmedido: " + ("; ".join(learning.proven(rows)) or "aún nada seguro"))
    trends = [t for t in _read(ROOT / "state" / "tendencias_long.json") if t["duracion"] >= 600]
    out.append("\n# LARGOS DE OTROS CANALES QUE HAN TRIUNFADO (solo para aprender el mecanismo del título; nunca la historia)")
    out += [f"{t['vistas']} visitas, {round(t['veces_lo_normal'])} veces lo normal, {t['duracion'] // 60} min: {t['titulo']}" for t in sorted(trends, key=lambda t: -t["veces_lo_normal"])[:25]]
    return "\n".join(out)


def main(args: list[str]) -> int:
    command = args[0] if args else ""
    if command == "faltan":
        need = missing()
        print(f"Largos por escribir: {need['long']} · Cortos por escribir: {need['short']}")
    elif command == "resultados":
        print(results())
    elif command == "montar":
        for name in args[1:]:
            path = Path(name)
            form, script = build(path.read_text(encoding="utf-8"))
            out = (SHORT if form == "short" else LONG) / f"{path.stem}.json"
            _save(out, script)
            print(out.relative_to(ROOT), sum(len(t.split()) for t, _ in units(script)), "palabras,", len(units(script)), "planos", check(script, form) or "bien")
    elif command == "pedir":
        folder, rows = Path(args[1]), []
        for name in args[2:]:
            script = _read(Path(name))
            count = 5
            rows += [{"n": f"{Path(name).stem}-{i}", "t": t, "q": q, "k": count} for i, (t, q) in enumerate(units(script), 1)]
        for old in (folder / "fotos").glob("cand-*.jpg"):  # que no se confundan con las de otro día
            old.unlink()
        _save(folder / "mini" / "busquedas.json", rows)
        (folder / "mini" / "modo").write_text("candidatos\n", encoding="utf-8")
        print(len(rows), "búsquedas")
    elif command == "poner":
        path = Path(args[1])
        script = place(_read(path), path.stem, _read(Path(args[2])), Path(args[3]).read_text(encoding="utf-8"))
        _save(path, script)
        print([i for i, g in enumerate(clips_of(script), 1) if not g] or "todos los planos tienen imagen")
    elif command == "comprobar":
        from .config import load_config
        from .story_memory import StoryMemory
        memory, bad = StoryMemory([ROOT / p for p in load_config(None)["state"]["memory_files"]]), 0
        for form in ("long", "short"):
            for path in unused(form):
                script = _read(path)
                errors, notes = check(script, form), []
                if not errors:
                    notes, again = advice(script, form), memory.repeats(" ".join(t for t, _ in units(script)))
                    if again and form == "short":
                        errors.append(f"se parece demasiado a «{again}», ya contada")
                    elif again:  # en un texto largo coinciden muchas palabras corrientes: es solo un aviso
                        notes.append(f"comparte palabras con «{again}»: comprueba que es otra historia")
                bad += bool(errors)
                print("MAL " if errors else "BIEN", path.name, "|", script.get("title"), "|", "; ".join(errors + notes))
        return 1 if bad else 0
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
