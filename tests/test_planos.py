from types import SimpleNamespace

from src.video_builder import fit_shots
from src.visual_match import hand_picked
from src.visuals import Asset, VisualLibrary, is_real


def a(n): return Asset(n, f"http://x/{n}", "video", "x", "p")


def test_only_real_pictures():
    for tags in ("green screen, door", "man, 3d, render", "anime, fox", "cartoon car", "toy, car"):
        assert not is_real({"tags": tags})
    assert is_real({"tags": "old man, street"}) and not is_real({"tags": "man", "isAiGenerated": True})


def test_no_more_shots_than_approved_pictures():
    approved = {0: [1], 1: [1, 2], 2: [1], 3: [1], 4: [1]}
    assert fit_shots([(0, 100), (0, 100), (1, 90), (1, 91), (5, 80), (5, 80)], approved, 240) == [(0, 200), (1, 90), (1, 91), (5, 160)]
    assert fit_shots([(0, 200), (0, 200), (0, 200)], approved, 240) == [(0, 200)] * 3
    assert fit_shots([(0, 100), (0, 100)], {}, 240) == [(0, 100), (0, 100)]


def test_never_uses_an_unreviewed_shot(tmp_path, monkeypatch):
    class Stock:
        def search(self, query, portrait): return [a("tigre")]
    monkeypatch.setattr("src.visuals.download", lambda url, target: target.write_bytes(b"x"))
    lib = VisualLibrary({"fallback_query": "f"}, (1920, 1080), tmp_path, Stock())
    lib.chosen = {i: [a(f"bueno-{i}")] for i in range(40)}
    for i in range(45):
        lib.get("q", i, i)
    lib.get("q", 99, 3)
    assert lib.generated == 0 and "pixabay" not in lib.credits and "tigre" not in lib.recent
    assert all(uid not in lib.recent[max(0, k - 25):k] for k, uid in enumerate(lib.recent[:45]))


def test_hand_picked_shots(tmp_path, monkeypatch):
    monkeypatch.setattr("src.visual_match.time.sleep", lambda s: None)
    lib = VisualLibrary({"fallback_query": "f", "avoid": ["v1"]}, (1920, 1080), tmp_path, SimpleNamespace(by_id=lambda n: a(n) if n != "v9" else None))
    assert hand_picked(lib, [["v1", "i2"], ["v9"], ["i2"]]) == 2
    assert [x.uid for x in lib.chosen[0]] == ["v1", "i2"] and "v1" not in lib.used


def test_written_shorts_are_valid():
    import json
    from types import SimpleNamespace as N
    from src.config import ROOT
    from src.main import ready_script
    from src.script_generator import finalize, validate_script
    for path in (ROOT / "guiones" / "cortos").glob("*.json"):
        s = json.loads(path.read_text(encoding="utf-8"))
        assert all(x["clips"] for x in s["scenes"]) and len(s["title"]) <= 75
        base = {k: v for k, v in s.items() if k not in ("field", "style")} | {"analysis": dict.fromkeys(("why_it_worked", "curiosity_gap", "pacing", "title_structure"), "")}
        base["scenes"] = [{k: x[k] for k in ("narration", "visual_query")} for x in s["scenes"]]
        assert validate_script(base, min_words=80, max_words=120, spanish=True) == []
        done = finalize(s, "Pie.")
        assert done["scenes"][0]["clips"] and "Relato de ficción" in done["description"]
        assert ready_script(N(entries=[]), "guiones/cortos")


def test_no_undefined_names():
    """Un nombre sin definir en una rama poco usada no se nota hasta que falla en GitHub."""
    import ast
    import builtins
    from src.config import ROOT
    for path in (ROOT / "src").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        known = set(dir(builtins)) | {"__file__"}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                known.add(node.name)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                known |= {(a.asname or a.name).split(".")[0] for a in node.names}
            elif isinstance(node, ast.arg):
                known.add(node.arg)
            elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
                known.add(node.id)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                known.add(node.name)
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        assert used <= known, f"{path.name}: {used - known}"
