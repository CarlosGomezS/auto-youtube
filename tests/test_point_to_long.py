from src.main import point_to_long


def entry(name, when, **more):
    return {"format": "long", "status": "uploaded", "youtube_id": name, "title": f"Historia {name}", "date": when, "plan": {"youtube": when}, **more}


def test_names_the_latest_long_already_out_and_keeps_hashtags_last():
    longs = [entry("a", "2026-12-28T17:10:00+00:00"), entry("b", "2026-12-29T17:10:00+00:00"), entry("c", "2026-12-30T17:10:00+00:00")]
    text = point_to_long("Una frase.\n\n¿Y tú?\n#historias #familia", longs, "2026-12-30T12:00:00+00:00")
    assert "Historia b" in text and "youtu.be/b" in text and "Historia c" not in text
    assert text.endswith("#historias #familia") and "¿Y tú?" in text


def test_without_a_recent_long_nothing_changes():
    old = [entry("a", "2026-12-01T17:10:00+00:00"), entry("", "2026-12-29T17:10:00+00:00")]
    assert point_to_long("Hola\n#x", old, "2026-12-30T12:00:00+00:00") == "Hola\n#x"
