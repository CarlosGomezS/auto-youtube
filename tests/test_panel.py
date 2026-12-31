"""Ajustes del panel, reparto por horas y pulso de las redes."""
import json
from datetime import datetime, timedelta, timezone

from src import panel, planner as P, settings as S

NOW = datetime(2027, 1, 4, 8, 17, tzinfo=timezone.utc)  # 09:17 en España


def decided(tmp_path, **changes):
    path = tmp_path / "a.json"
    path.write_text(json.dumps(changes), encoding="utf-8")
    return S.load(path)


def entry(plan):
    return {"plan": plan, "status": "uploaded", "date": NOW.isoformat()}


def test_settings_survive_anything(tmp_path):
    assert S.load(tmp_path / "no.json")["count"]["short"] == {"youtube": 3, "tiktok": 3, "instagram": 3}
    odd = decided(tmp_path, shorts={"youtube": 99, "tiktok": "muchos", "instagram": 0}, largos=[], horas={"modo": "manual", "shorts": {"youtube": ["25:00", "9:5", "10:30"]}})
    assert odd["count"]["short"] == {"youtube": 6, "tiktok": 3, "instagram": 0} and odd["hours"]["short"]["youtube"] == ["10:30"]
    assert S.per_day(odd, "short") == 6 and S.per_day(decided(tmp_path, pausado=True), "short") == 0


def test_each_network_gets_its_own_amount(tmp_path):
    chosen = decided(tmp_path, shorts={"youtube": 3, "tiktok": 1, "instagram": 0})
    entries = []
    for i in range(4):
        plan = P.plan("short", chosen, entries, NOW + timedelta(hours=i / 2), {})
        entries.append(entry(plan))
    days = [{n: t[:10] for n, t in e["plan"].items()} for e in entries]
    assert days[0] == {"youtube": "2027-01-04", "tiktok": "2027-01-04"}
    assert days[1] == days[2] == {"youtube": "2027-01-04"} and days[3] == {"youtube": "2027-01-05", "tiktok": "2027-01-05"}
    assert len({e["plan"]["youtube"] for e in entries}) == 4


def test_manual_hours_and_stop_when_two_days_are_full(tmp_path):
    chosen = decided(tmp_path, shorts={"youtube": 1, "tiktok": 0, "instagram": 0}, horas={"modo": "manual", "shorts": {"youtube": ["20:45"]}})
    first = P.plan("short", chosen, [], NOW)
    assert first == {"youtube": "2027-01-04T19:45:00+00:00"}
    second = P.plan("short", chosen, [entry(first)], NOW)
    assert second["youtube"].startswith("2027-01-05") and P.plan("short", chosen, [entry(first), entry(second)], NOW) == {}


def test_hours_follow_the_audience_once_there_is_data():
    base = P.best_hours(P.hour_values({}, 0, {}), 3)
    curve = {h: 10 for h in range(24)} | {10: 900, 11: 900}
    assert not {"09:00", "10:00", "11:00"} & set(base) and {"09:00", "10:00", "11:00"} & set(P.best_hours(P.hour_values(curve, 20, {}), 3))
    assert P.best_hours(P.hour_values(curve, 1, {}), 3) == base  # un día no basta
    assert "16:00" in P.best_hours(P.hour_values({}, 0, {16: [2.0] * 8}), 2)


def test_pulse_counts_only_new_views():
    def rows(views, days=5):
        return [{"id": "a", "networks": {"youtube": {"views": views, "days": days}, "instagram": {"views": None, "days": 1}}}]
    pulse = panel.take_pulse({}, rows(1000), {"suscriptores": 7}, NOW)
    assert pulse["dias"]["2027-01-04"] == {"youtube": 0, "suscriptores": 7} and "horas" not in pulse
    pulse = panel.take_pulse(pulse, rows(1060), {}, NOW + timedelta(minutes=20))
    assert pulse["dias"]["2027-01-04"]["youtube"] == 60 and pulse["horas"] == {"2027-01-04T09": 60}


def test_voice_quota_stops_new_attempts(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "ROOT", tmp_path)
    (tmp_path / "state").mkdir()
    assert P.voice_left(NOW)
    (tmp_path / "state" / "voz_short.json").write_text('{"dia": "2027-01-04", "usos": {}, "agotada": true}')
    assert not P.voice_left(NOW) and P.voice_left(NOW + timedelta(days=1))


def test_un_dia_suelto_cambia_las_cantidades_y_luego_vuelven(tmp_path):
    from src import settings
    file = tmp_path / "a.json"
    file.write_text('{"shorts": {"youtube": 2}, "solo": {"2026-12-28": {"shorts": {"youtube": 5}, "largos": {"youtube": 3}}}}')
    special, normal = settings.load(file, "2026-12-28"), settings.load(file, "2026-12-29")
    assert (special["count"]["short"]["youtube"], special["count"]["long"]["youtube"]) == (5, 3)
    assert (normal["count"]["short"]["youtube"], normal["count"]["long"]["youtube"]) == (2, 2)


def test_half_in_the_morning_and_half_in_the_evening():
    values = P.hour_values({}, 0, {})
    for count, morning in ((4, 2), (2, 1), (3, 1)):
        hours = P.split_hours(values, count, 10)
        assert len(hours) == count and sum(h < "15:00" for h in hours) == morning
