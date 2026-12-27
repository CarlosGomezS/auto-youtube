from types import SimpleNamespace

from src import visuals


def test_pixabay_search(monkeypatch):
    def rendition(w, h, size, url="u"):
        return {"width": w, "height": h, "size": size, "url": f"{url}{w}" if size else ""}

    def hit(i, **videos):
        return {"id": i, "duration": 10, "user": "Ana", "pageURL": f"p{i}", "tags": "forest", "videos": videos}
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


def test_clips_about_the_query_come_first(monkeypatch):
    def hit(i, tags):
        return {"id": i, "duration": 10, "user": "A", "pageURL": "p", "tags": tags,
                "videos": {"medium": {"width": 1080, "height": 1920, "size": 9, "url": f"u{i}"}}}
    hits = [hit(1, "clock, steampunk, gears"), hit(2, "camera, photography"), hit(3, "old, cameras, vintage")]
    monkeypatch.setenv("PIXABAY_API_KEY", "clave-prueba")
    photo = {"id": 9, "largeImageURL": "f", "user": "A", "pageURL": "p", "tags": "old, camera"}
    monkeypatch.setattr(visuals, "request", lambda method, url, **k: SimpleNamespace(
        json=lambda: {"hits": hits if "videos" in url else [photo]}))
    found = visuals.Pixabay().search("old camera", True)
    assert [a.uid for a in found] == ["pixabay-v3", "pixabay-i9", "pixabay-v2", "pixabay-v1"]
