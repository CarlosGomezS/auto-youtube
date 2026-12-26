from types import SimpleNamespace

from src import visuals


def test_pixabay_search(monkeypatch):
    def rendition(w, h, size, url="u"):
        return {"width": w, "height": h, "size": size, "url": f"{url}{w}" if size else ""}

    def hit(i, **videos):
        return {"id": i, "duration": 10, "user": "Ana", "pageURL": f"p{i}", "videos": videos}
    hits = [
        hit(1, large=rendition(3840, 2160, 40_000_000), medium=rendition(1920, 1080, 9_000_000)),
        hit(2, large=rendition(3840, 2160, 300_000_000), medium=rendition(1920, 1080, 9_000_000)),
        hit(3, large=rendition(0, 0, 0), medium=rendition(1080, 1920, 9_000_000)),
    ]
    monkeypatch.setenv("PIXABAY_API_KEY", "clave-prueba")
    monkeypatch.setattr(visuals, "request", lambda *a, **k: SimpleNamespace(json=lambda: {"hits": hits}))
    pixabay = visuals.Pixabay()
    # Vertical: primero el clip vertical; el 4K solo si no pesa demasiado.
    assert [(a.uid, a.url) for a in pixabay.search("forest", True)] == [
        ("pixabay-v3", "u1080"), ("pixabay-v1", "u3840"), ("pixabay-v2", "u1920")]
    assert [a.url for a in pixabay.search("forest", False)] == ["u1920", "u1920", "u1080"]
