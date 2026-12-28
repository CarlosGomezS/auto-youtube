"""Rasgos medidos, criterio del dueño y diario de lo aprendido."""
import json

from src import changes, learning as L, observe as O


def video(i, score_views, title, text="Mi madre dejaba dos tazas cada noche. " + "palabra " * 95):
    return {"id": f"v{i}", "youtube_id": f"v{i}", "title": title, "text": text, "form": "short", "field": "vecinos", "style": "carta", "sound": "piano",
            "networks": {"youtube": {"views": score_views, "days": 3, "likes": 5, "comments": 1, "sent": "2027-01-04T17:10:00Z"}}}


def test_traits():
    seen = O.traits(video(1, 10, "Por qué mi madre ponía dos tazas"))
    assert seen == {"titulo": "empieza por «Por qué»", "titulo_largo": "título de 7 a 10 palabras", "arranque": "una costumbre extraña", "duracion": "de 35 a 45 segundos",
                    "protagonista": "madres", "hora": "por la tarde", "dia": "entre semana", "mecanismo": "alguien hace algo raro a la vista"}
    assert O.mechanism("Lo que mi madre guardaba en el cajón", "x") == "un objeto guardado"
    assert O.opening("¿Quién encendía el farol? Nadie.") == "una pregunta" and O.opening("Encontré un sobre sin abrir. Era suyo.") == "un hallazgo"
    assert O.title_kind("Lo que mi padre callaba") == "empieza por «Lo que»" and O.title_kind("¿Quién llamaba?") == "es una pregunta"
    long = O.traits({"title": "Historias emotivas: nueve", "text": "a: b / c: d", "form": "long", "networks": {}})
    assert long == {"titulo": "colección de historias", "titulo_largo": "título de hasta 6 palabras"}


def test_measured_traits_reach_the_writer(tmp_path, monkeypatch):
    rows = L.score([video(i, 900, f"Por qué pasó {i}") for i in range(4)] + [video(9 + i, 60, f"El farol {i}") for i in range(5)])
    advantage = L.effects(rows, "titulo")
    assert advantage["empieza por «Por qué»"][0] > .5 and advantage["empieza por «Por qué»"][1] == 4
    said = L.proven(rows)
    assert any("Por qué" in x and "+" in x for x in said) and not any("tarde" in x for x in said)
    assert L.proven(rows[:2]) == []
    monkeypatch.setattr(L, "LESSONS", tmp_path / "l.json")
    monkeypatch.setattr(L, "load", lambda form: rows)
    assert L.lessons_for("short")["medido_en_el_canal"] == said


def test_new_followers_count():
    rows = [video(i, 500, "t") for i in range(6)]
    for i, r in enumerate(rows):
        r["retencion"] = {"suscriptores": 40 if i == 0 else 1}
    L.score(rows)
    assert rows[0]["score"] > rows[1]["score"]


def test_diary_and_everything_observed_reaches_the_analyst(tmp_path, monkeypatch):
    rows = L.score([video(i, 100 * (i + 1), f"Título {i}") for i in range(5)])
    for name, file in (("RESULTS", "r"), ("LESSONS", "l"), ("DIARY", "d")):
        monkeypatch.setattr(L, name, tmp_path / f"{file}.json")
    monkeypatch.setattr(L, "TRENDS", tmp_path)
    (tmp_path / "r.json").write_text(json.dumps({"short": rows}))

    class LLM:
        def ask(self, system, messages, schema):
            self.seen = json.loads(messages[0]["content"])
            return json.dumps({"resumen": "r", "repetir": ["a"], "evitar": [], "probar": [], "nuevo": ["Gustan las costumbres raras"], "confirmado": [], "descartado": []})
    llm = LLM()
    for _ in range(2):
        L.write_lessons(llm, "short", {"comentarios": [{"titulo": "x", "comentario": "me hizo llorar"}], "titulos_cambiados": []})
    assert llm.seen["comentarios"] and "titulos_cambiados" not in llm.seen and "arranque" in llm.seen["ventajas"]
    diary = json.loads((tmp_path / "d.json").read_text())
    assert len(diary) == 1 and diary[0]["nuevo"] == ["Gustan las costumbres raras"]


def test_owner_choices(tmp_path, monkeypatch):
    monkeypatch.setattr(O, "STATE", tmp_path)
    (tmp_path / "rescates.json").write_text(json.dumps({"b": {}}))
    folder = tmp_path / "c"
    changes.save("a", {"cancelled": True}, folder)
    changes.save("b", {"title": "automático"}, folder)
    changes.save("c", {"title": "a mano"}, folder)
    entries = [{"youtube_id": i, "title": f"T{i}"} for i in "abcd"]
    decided = {"orders": [{"like": "d", "idea": ""}, {"like": "", "idea": "un farero"}], "excluded": [], "notes": ""}
    assert O.owner_choices(entries, decided, folder) == {"ha_pedido_otro_como": ["Td"], "ideas_que_ha_pedido": ["un farero"], "ha_cancelado": ["Ta"], "titulos_que_ha_puesto_a_mano": ["a mano"]}


def test_best_and_worst_texts_and_role_reach_the_writer(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "LESSONS", tmp_path / "no.json")
    rows = L.score([video(i, 10 ** (i % 4 + 1), f"Título {i}") for i in range(8)])
    monkeypatch.setattr(L, "load", lambda form: rows if form == "short" else [])
    said = L.lessons_for("short")
    assert said["los_que_mas_han_gustado"][0]["visitas"] == 10000 and said["los_que_menos"][-1]["visitas"] == 10
    assert L.lessons_for("long")["cortos_que_mas_han_gustado"]
    assert [L.role(n)[:3] for n in range(4)] == ["A L", "A L", "PRU", "A L"]


def test_first_day_is_frozen_and_compared():
    from datetime import datetime, timezone
    from src.panel import first_day, progress
    rows = lambda views: {"short": [{"id": "a", "networks": {"youtube": {"sent": "2027-01-04T10:00:00Z", "views": views}, "tiktok": {"sent": "2027-01-04T10:00:00Z", "views": None}}}]}
    at = lambda d, h: datetime(2027, 1, d, h, tzinfo=timezone.utc)
    known = first_day({}, rows(50), at(4, 20))
    known = first_day(first_day(known, rows(200), at(5, 9)), rows(900), at(6, 9))
    assert known["a"]["vistas"] == 200 and progress(known)["short"] == [{"dia": "2027-01-04", "videos": 1, "mediana": 200, "mejor": 200, "cerrado": True}]


def test_no_rules_from_luck(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "LESSONS", tmp_path / "l.json"); monkeypatch.setattr(L, "DIARY", tmp_path / "d.json"); monkeypatch.setattr(L, "TRENDS", tmp_path)
    (tmp_path / "tendencias_long.json").write_text('[{"titulo": "Ajeno"}]')
    rows = L.score([video(i, i + 1, f"Título {i}") for i in range(5)])
    monkeypatch.setattr(L, "load", lambda form: rows)

    class LLM:
        def ask(self, system, messages, schema):
            self.seen = json.loads(messages[0]["content"])
            return json.dumps({"resumen": "r", "repetir": ["maestros"], "evitar": ["taxistas"], "probar": ["p"], "nuevo": ["n"], "confirmado": [], "descartado": []})
    llm = LLM()
    found = L.write_lessons(llm, "long")
    assert found["repetir"] == [] and found["evitar"] == [] and found["probar"] == ["p"] and llm.seen["videos_puntuados"] == 0
    assert not (tmp_path / "d.json").exists()
