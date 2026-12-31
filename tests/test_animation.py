import json

import pytest

from src import animation, workshop
from src.long_builder import join_own

PLAN = {"nombre": "prueba", "formato": "vertical", "personajes": {"ana": "A sweet old woman with curly white hair and a lilac cardigan."},
        "escenas": [{"quien": ["ana"], "dibujo": "The old woman looks out of the window.", "movimiento": "She blinks slowly and smiles gently."}] * 3}


def test_plan_problems():
    assert animation.problems(PLAN) == []
    bad = {**PLAN, "nombre": "Con Espacios", "escenas": [{**PLAN["escenas"][0], "quien": ["luis"]}]}
    assert len(animation.problems(bad)) == 2


def test_every_item_is_done_once():
    names = animation.items(PLAN, "dibujos")
    assert names == ["001", "002", "003"]
    assert sorted(n for p in range(2) for n in animation.share(names, p, 2)) == names
    assert animation.items(PLAN, "clips", "2 3") == ["002", "003"] and animation.items(PLAN, "reparto") == ["ana"]


def test_place_covers_every_sentence():
    script = {"chapters": [{"paragraphs": ["a", "b"]}, {"paragraphs": ["c", "d", "e"]}]}
    plan = {**PLAN, "escenas": [{**PLAN["escenas"][0], "hasta": n} for n in (3, 4, 5)]}
    placed = animation.place(json.loads(json.dumps(script)), plan)
    assert [c["clips"] for c in placed["chapters"]] == [[["d:clips-prueba/001.mp4"]] * 2, [["d:clips-prueba/001.mp4"], ["d:clips-prueba/002.mp4"], ["d:clips-prueba/003.mp4"]]]
    with pytest.raises(SystemExit):
        animation.place(json.loads(json.dumps(script)), PLAN)


def test_same_scene_is_one_shot():
    names = [["d:x/1.mp4"], ["d:x/1.mp4"], ["d:x/2.mp4"], ["v1"], ["v1"]]
    assert join_own([(0, 10), (1, 20), (2, 5), (3, 4), (4, 4)], names) == [(0, 30), (2, 5), (3, 4), (4, 4)]


def test_cover_is_drawn_and_used(tmp_path):
    from PIL import Image

    from src.thumbnail import build_doll_cover
    from src.video_builder import FONTS
    plan = {**PLAN, "portada": {"quien": ["ana"], "dibujo": "Close-up of the old woman crying and smiling."}}
    assert animation.problems(plan) == [] and animation.items(plan, "dibujos")[0] == "portada" and "portada" not in animation.items(plan, "clips")
    assert animation.place({"scenes": [{}, {}, {}]}, plan)["cover"] == "d:dibujos-prueba/portada.png"
    Image.new("RGB", (576, 1024), "#886644").save(tmp_path / "d.png")
    for vertical, size in ((True, (1080, 1920)), (False, (1280, 720))):
        with Image.open(build_doll_cover(tmp_path / "d.png", "Cada día, por primera vez", FONTS / "Baloo2.ttf", tmp_path / "p.jpg", vertical)) as image:
            assert image.size == size


def test_retouch_drops_bad_frames(tmp_path):
    import subprocess
    source, target = tmp_path / "c.mp4", tmp_path / "f.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=96x160:r=24:d=1", str(source)], check=True)
    assert animation.retouch(source, target, "3 4 20-23")
    seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(target)], capture_output=True, text=True).stdout)
    assert abs(seconds - 18 * 2 * 1.6 / 24) < 0.1


def test_smooth_keeps_only_the_first_frames(tmp_path):
    import subprocess
    source, target = tmp_path / "c.mp4", tmp_path / "f.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=96x160:r=24:d=1", str(source)], check=True)
    assert animation.main(["suavizar", str(source), str(target), "9"]) == 0
    size = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration", "-of", "csv=p=0", str(target)], capture_output=True, text=True).stdout.split()
    assert size[0] == "1080,1920" and 2.8 < float(size[1]) < 3.8


def test_only_dolls_are_published(tmp_path):
    from pathlib import Path

    from src import main, visuals
    clip = "d:clips-x/001.mp4"
    assert main.all_dolls({"scenes": [{"clips": [clip]}]}) and main.all_dolls({"chapters": [{"clips": [[clip], [clip]]}]})
    for bad in ({"scenes": [{"clips": [clip]}, {"clips": ["v12"]}]}, {"scenes": [{}]}, {"scenes": [{"clips": ["d:dibujos-x/001.png"]}]}, {"chapters": [{"paragraphs": ["a"]}]}):
        assert not main.all_dolls(bad)
    visuals.only_own(Path("propio_001.mp4"), [clip])
    visuals.only_own(Path("clip_001.mp4"), ["v12"])
    with pytest.raises(RuntimeError):
        visuals.only_own(Path("clip_001.mp4"), [clip])
