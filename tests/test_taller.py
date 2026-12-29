"""El taller: borradores, imágenes elegidas y que una historia mal hecha se salte sin parar nada."""
import json
from types import SimpleNamespace as N

import pytest

from src import main, workshop as w

LINES = ["Cada lunes, mi abuela tendía una camisa que no era de nadie.", "La lavaba a mano, la planchaba y la volvía a guardar.", "Mi madre le decía que aquello era perder el tiempo y el jabón.",
         "Ella sonreía, y el lunes siguiente la tendía otra vez al sol.", "Un día le pregunté de quién era, y tardó en contestar.", "Me señaló la ventana del edificio de enfrente, siempre cerrada.",
         "Allí vivía un hombre que había perdido a toda su familia.", "Si ve ropa en mi cuerda, me dijo, sabrá que aquí hay alguien.", "Entonces la cortina se movió, y una mano saludó despacio.", "Mi abuela dobló la camisa y puso agua para dos cafés."]
HEAD = """tema: camisa tendida cada lunes
angulo: Tiende una camisa para acompañar a un vecino
titulos: Por qué mi abuela tendía una camisa ajena | La camisa que nadie se ponía nunca | Mi abuela tendía ropa para un vecino
descripcion: Mi abuela tendía una camisa.\\n\\n¿A quién te recuerda?\\n#abuelas #historias
etiquetas: historias emotivas, abuelas, relato corto
miniatura: No era de nadie
campo: vecinos
estilo: gesto
---
"""


def draft():
    return w.build(HEAD + "\n".join(f"{t}|white shirt clothesline" for t in LINES))


def test_draft_becomes_a_valid_short():
    form, script = draft()
    assert form == "short" and w.check(script, form) == [] and "\n\n" in script["description"]
    found = {f"x-{i}": [f"v{i}{k}" for k in range(1, 6)] for i in range(1, 11)}
    w.place(script, "x", found, ";".join(f"{i}:2" for i in range(1, 10)))
    assert "hay planos sin imagen elegida" in w.check(script, form)
    w.place(script, "x", found, "10:3.4,=i99")
    assert w.clips_of(script)[9] == ["v34", "i99"] and w.check(script, form) == []


def test_long_draft_keeps_chapters_and_pauses():
    form, script = w.build(HEAD.replace("---", "busqueda_miniatura: old woman\naspecto: old woman coat\nmundo: Un barrio\n---")
                           + "# Uno | Tiende la camisa\n" + LINES[0] + "|shirt|l\n" + LINES[1] + "|washing\n# Dos | Saluda\n" + LINES[8] + "|curtain|s")
    assert form == "long" and [c["pauses"] for c in script["chapters"]] == [["long", ""], ["short"]]
    assert any("palabras" in e for e in w.check(script, form))
    w.place(script, "x", {}, "1:=v1 2:=v2 3:=i3")
    assert [c["clips"] for c in script["chapters"]] == [[["v1"], ["v2"]], [["i3"]]]


def test_a_bad_story_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "ROOT", tmp_path)
    folder = tmp_path / "guiones" / "cortos"
    folder.mkdir(parents=True)
    good = draft()[1]
    (folder / "1.json").write_text("{roto", encoding="utf-8")
    (folder / "2.json").write_text(json.dumps({**good, "title": "Sin escenas", "scenes": []}), encoding="utf-8")
    (folder / "3.json").write_text(json.dumps(good), encoding="utf-8")
    assert main.ready_script(N(entries=[]), "guiones/cortos")[1]["title"] == good["title"]
    assert main.ready_script(N(entries=[{"title": good["title"], "status": "uploaded"}]), "guiones/cortos") is None


@pytest.mark.parametrize("broken", [{}, {"title": "x"}, {"chapters": None}])
def test_check_never_breaks(broken):
    assert w.check(broken, "long")


def test_bets_and_results(monkeypatch, tmp_path):
    form, script = w.build(HEAD.replace("---", "apuesta: Se quedarán por el roce\n---") + "\n".join(f"{t}|shirt" for t in LINES))
    assert script["apuesta"] == "Se quedarán por el roce" and w.check(script, form) == []
    from src import learning
    row = {"title": "Uno", "score": .5, "text": "Texto", "apuesta": "Por el roce", "networks": {"youtube": {"views": 90, "likes": 3, "days": 1.2}}, "retencion": {"se_quedan": 61.0}, "rasgos": {}}
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "tendencias_long.json").write_text("[]", encoding="utf-8")
    monkeypatch.setattr(w, "ROOT", tmp_path)
    monkeypatch.setattr(learning, "load", lambda f: [row] if f == "short" else [])
    text = w.results()
    assert "Uno" in text and "se_quedan 61.0" in text and "apuesta: Por el roce" in text


def test_reach_says_who_stays(monkeypatch):
    from src import audience
    def report(session, start, metrics, **k):
        if "dimensions" in k and k["dimensions"] == "insightTrafficSourceType":
            return [["YT_SEARCH", 7], ["SUBSCRIBER", 0]]
        return [["a", 200, 130 if "engagedViews" in metrics else 4], ["pocas", 5, 5]]
    monkeypatch.setattr(audience, "_report", report)
    found = audience.reach(None, "2026-01-01", {"a": {"form": "short"}, "pocas": {"form": "short"}, "largo": {"form": "long"}})
    assert found == {"a": {"se_quedan": 65.0, "compartidos": 4}, "largo": {"llegan_por": {"YT_SEARCH": 7}}}
