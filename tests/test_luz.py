from PIL import Image

from src.video_builder import brightness, lift


def test_dark_shots_are_lifted_and_bright_ones_stay():
    assert lift(120) == "null"
    assert "gamma=1.3" in lift(50)
    assert "gamma=1.600" in lift(5)  # con tope, para no sacar ruido


def test_brightness_measures_the_picture(tmp_path):
    Image.new("RGB", (320, 180), (40, 40, 40)).save(tmp_path / "a.png")
    assert 35 < brightness(tmp_path / "a.png", "image", tmp_path, "x") < 45
    assert brightness(tmp_path / "no.png", "image", tmp_path, "y") == 255.0


def test_long_stories_are_bright_and_loud_enough():
    """El largo heredaba la noche y el volumen bajo de los vídeos para dormir."""
    import yaml
    from src.config import ROOT
    render = next(v for k, v in _find(yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))) if k == "novela")["render"]
    assert render["grade"] == "clear" and render["lift"] and render["loudness_lufs"] >= -15


def _find(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, dict):
                yield key, value
                yield from _find(value)
