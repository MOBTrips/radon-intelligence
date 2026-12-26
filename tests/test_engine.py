import asyncio
import math
import random
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from custom_components.radon_intelligence.analysis import project, replay
from custom_components.radon_intelligence.archive import Archive, pack, score_live
from custom_components.radon_intelligence.config_flow import validate
from custom_components.radon_intelligence.coordinator import combine, forecast_weather
from custom_components.radon_intelligence.learning import effects, feature_rows, predict, train
from custom_components.radon_intelligence.reports import enhance, payload
from custom_components.radon_intelligence.rules import (
    PROFILES,
    alert,
    averages,
    command,
    control,
    moisture,
    normalize,
    within,
)


@pytest.mark.parametrize(
    "role,x,u,y",
    [
        ("radon", 37, "Bq/m³", 1),
        ("radon", 4, "pCi/L", 4),
        ("radon", 0, "Bq/m3", 0),
        ("radon", -1, "pCi/L", None),
        ("radon", "nan", "pCi/L", None),
        ("radon", 1, "ppm", None),
        ("radon", "unavailable", "", None),
        ("temperature", 32, "°F", 0),
        ("wind", 10, "mph", 4.4704),
        ("pressure", 1, "psi", 68.94757),
        ("humidity", 101, "%", None),
        ("airflow", 2, "m³/h", 1.177156),
        ("power", 0.1, "kW", 100),
        ("co2", "unknown", "ppm", None),
        ("fireplace", "off", "", 0),
        ("pm25", 13, "µg/m³", 13),
    ],
)
def test_units(role, x, u, y):
    assert (
        normalize(role, x, u) == pytest.approx(y)
        if y is not None
        else normalize(role, x, u) is None
    )


@pytest.mark.parametrize("profile", PROFILES)
def test_alert(profile):
    s = {}
    c = {"sensitivity": profile}
    a, b, d, e, f = PROFILES[profile]
    for n in range(0, b * 3600, 60):
        assert alert(s, a, n, c) is None
    assert alert(s, a, b * 3600, c) == "Watch"
    now = b * 3600 + 1
    assert alert(s, 4, now, c) == "High"
    assert alert(s, None, now + 10, c) is None and s["level"] == 3
    assert alert(s, 3.9, now + 30, c) is None
    for n in range(0, 3600, 60):
        assert alert(s, 1, now + 60 + n, c) is None
    assert alert(s, 1, now + 3660, c) == "Recovered"


def test_gaps_repeat_and_persist():
    s = {}
    alert(s, 2, 0, {})
    assert alert(s, 2, 11000, {}) is None
    assert alert(s, 4, 11001, {}) == "High"
    assert alert(s.copy(), 4, 11061, {}) is None
    assert alert(s, 4, 11001 + 21600, {}) == "High"
    assert averages({1: 2, 2: 4}, 4, 1, 0)["3h"]["value"] is None
    assert "3h" not in averages({}, 4, 24, 0)
    assert within(0, 21, 7) and within(23, 21, 7) and not within(14, 21, 7)
    assert moisture(None, 55) == (None, None)
    assert moisture(20, 50) == pytest.approx((9.26, 8.62), abs=0.04)


def test_dst():
    tz = ZoneInfo("America/Chicago")
    h = int(datetime(2026, 11, 1, 1, tzinfo=tz).timestamp() // 3600)
    assert (
        datetime.fromtimestamp(h * 3600, tz).hour == datetime.fromtimestamp((h + 1) * 3600, tz).hour
    )
    assert averages({h: 1, h + 1: 2, h + 2: 3}, h + 3, 1, h)["3h"]["value"] == 2


CFG = dict(
    mode="Auto",
    switch="switch.test",
    commissioned=True,
    require_blower=True,
    grace=60,
    min_cfm=50,
    watts=10,
    min_on=10,
    max_on=45,
    min_off=10,
    daily=200,
    starts_hour=2,
    fireplace="binary_sensor.fire",
    conflict="binary_sensor.other",
    power="sensor.power",
    aqi="sensor.aqi",
    airflow="sensor.blower",
    temperature="sensor.a",
    humidity="sensor.b",
    outside_temperature="sensor.c",
    outside_humidity="sensor.d",
    moisture=True,
    rain_block=True,
    rain="sensor.rain",
    cold=0,
    hot=35,
    monitors=["sensor.room"],
)
ENV = dict(
    fireplace=0,
    conflict=0,
    power=0,
    airflow=0,
    aqi=45,
    temperature=21,
    humidity=50,
    outside_temperature=10,
    outside_humidity=40,
    rain=0,
)


@pytest.mark.parametrize(
    "key,v",
    [
        ("fireplace", 1),
        ("fireplace", None),
        ("conflict", 1),
        ("power", None),
        ("aqi", 51),
        ("aqi", None),
        ("airflow", None),
        ("outside_temperature", -1),
        ("outside_temperature", 38),
        ("rain", 1),
        ("rain", None),
        ("humidity", None),
    ],
)
def test_interlock(key, v):
    p = control(1, CFG, {}, dict(ENV, **{key: v}), [2.5])
    assert p["demand"] and not p["permitted"] and not p["request"]
    assert command(1000, CFG, {"armed": True, "start": 998}, p, True, 113, 400) == "turn_off"


def test_deadband_and_forecast():
    mem = {}
    assert control(1, CFG, mem, ENV, [2])["request"]
    assert control(1, CFG, mem, ENV, [1.57])["request"]
    assert not control(1, CFG, mem, ENV, [1.4])["request"]
    assert not control(1, CFG, mem, ENV, [2, None])["request"]
    assert not control(1, CFG, mem, ENV, [1], True, True)["request"]
    c = dict(CFG, mode="Predictive Auto")
    assert not control(1, c, mem, ENV, [1], True, False)["request"]
    assert control(1, c, mem, ENV, [1], True, True)["request"]
    for q, w in [(55, False), (48, False), (45, True)]:
        assert control(1, CFG, mem, dict(ENV, aqi=q), [3])["request"] == w


def test_ownership():
    p = control(1000, CFG, {}, ENV, [2])
    assert command(1000, CFG, {}, p, False, 0, 0) is None
    m = dict(armed=True, stop=0)
    assert command(1000, CFG, m, p, False, 0, 0) == "turn_on"
    for kwargs in [
        dict(stop=950),
        dict(starts=[760, 800]),
        dict(hold="manual"),
        dict(runs=[[700, 11000]]),
    ]:
        assert command(1000, CFG, dict(m, **kwargs), p, False, 0, 0) is None
    assert command(1000, CFG, m, p, True, 113, 500) is None
    assert command(1000, CFG, m, p, None, 0, 0) is None
    for air, power in [(0, 100), (200, 0), (None, 100)]:
        assert command(1000, CFG, dict(m, start=930), p, True, power, air) == "turn_off"
    assert command(4000, CFG, dict(m, start=0), p, True, 112, 800) == "turn_off"
    m["start"] = 900
    assert command(1000, CFG, m, p, False, 0, 0) is None and "hold" in m


def test_profiles_and_validation():
    validate(CFG)
    for change in [
        {"switch": "switch.radon_fan"},
        {"conflict": None},
        {"monitors": ["x", "x"]},
        {"band": 2},
        {"retention": {"hour": -1}},
        {"max_on": 4},
        {"consent": True},
        {"sensitivity": "Custom", "watch": 5},
    ]:
        with pytest.raises(ValueError):
            validate(dict(CFG, **change))


def test_experiment():
    c = dict(CFG, mode="Experiment")
    assert not control(100, c, {}, ENV, [1])["request"]
    assert control(100, c, {"experiment_until": 110}, ENV, [1])["request"]
    assert not control(100, c, {"experiment_until": 110}, ENV, [2])["request"]


def test_storage(tmp_path):
    a = Archive(tmp_path, "a")
    b = Archive(tmp_path, "b")
    a.init()
    b.init()
    a.put("state", {0: {"a": 3}})
    a.put("hour", {10: {"test": 3}, 3600: {"test": 1}})
    assert not b.get("hour")
    b.restore(a.export())
    assert b.get("hour") == a.get("hour") and not b.get("state")
    with pytest.raises(ValueError):
        b.restore([["model", 0, {}]])
    a.maintenance(86420, {"hour": 1})
    assert list(a.get("hour")) == [3600]
    b.reset(["hour"])
    assert not b.get("hour")
    a.remove()
    assert not a.path.exists()


def test_weather_archive():
    t = 1767225600
    w = forecast_weather(
        {
            "weather.a": {
                "forecast": [
                    {"datetime": "2026-01-01T01:00:00+00:00", "temperature": 50},
                    {"datetime": "2026-01-01T00:00:00+00:00", "temperature": 85},
                ]
            }
        },
        {"weather": "weather.a"},
        t,
        "°F",
        "mph",
    )
    assert w == {"wx1_outside_temperature": 10}
    assert combine({t // 3600: {}}, {t: w})[t // 3600] == w


def test_temporal_model_and_no_future_leak():
    random.seed(123)
    rows = {
        i: {
            "sensor.room": 2 + math.sin(i * 0.1) + random.random() * 0.03,
            "wind": math.cos(i * 0.1),
        }
        for i in range(1500)
    }
    x = feature_rows(rows, "sensor.room")
    assert x[200]["lag_23"] == rows[177]["sensor.room"]
    m = train(rows, "sensor.room")
    assert len(m) == 5 and len(pack(m)) > 10
    for h, r in m.items():
        assert r["test_from"] > 950 and r["audit_n"] <= r["scores"]["persistence"]["n"]
        assert {
            "ridge",
            "seasonal",
            "persistence",
            "ensemble",
            "trend",
            "nonlinear",
            "room_only",
        } <= r["scores"].keys()
    assert predict(m, x[1499], 2, 0)["6"]["due"] == 21600
    assert not train({1: {"sensor.room": 1}}, "sensor.room")
    assert not predict({}, {"latest": 1}, 2, 0)["1"]["reliable"]
    a = project(rows, "sensor.room", {"window": 1}, 1, {}, m, 1000 * 3600, 2, ZoneInfo("UTC"), {})
    rows[1001]["sensor.room"] = 999
    assert (
        project(rows, "sensor.room", {"window": 1}, 1, {}, m, 1000 * 3600, 2, ZoneInfo("UTC"), {})
        == a
    )
    assert effects(rows, "sensor.room") == {}
    assert replay(rows, CFG)["missing"] == len(rows)


def test_issued_scoring():
    issues = {10: {"e": [1, [1, 2, 3, 4, 5], [1] * 5, [0] * 5, [2] * 5]}}
    assert not score_live(issues, {})[0]
    s, curves = score_live(issues, {3610: {"e": 2}})
    assert s["e"]["1"]["miss"] == 1 and not s["e"]["1"]["validated"]
    assert curves["e"]["1"] == [[3610, 1, 2]]


def test_ai(tmp_path):
    async def run():
        db = Archive(tmp_path, "ai")
        db.init()
        calls = []

        async def call(*args, **kwargs):
            calls.append(str(args))
            return {"data": '["measurements"]'}

        h = SimpleNamespace(
            c={"provider": "ai_task.test", "share": ["measurements"], "cap": 1},
            data={
                "home": {"value": 2, "count": 1, "highest": "Private Name"},
                "rooms": {"sensor.source": {}},
            },
            healthy=True,
            worker=asyncio.to_thread,
            db=db,
            ai_lock=asyncio.Lock(),
            cached={},
            sent={},
            hass=SimpleNamespace(services=SimpleNamespace(async_call=call)),
        )
        assert not await enhance(h, "query")
        h.c["consent"] = True
        assert not await enhance(h, "query", {"stale": 1})
        assert await enhance(h, "query", payload(h))
        assert await enhance(h, "query")
        h.data["home"]["value"] = 3
        assert not await enhance(h, "query")
        assert (
            len(calls) == 1 and "Private Name" not in calls[0] and "sensor.source" not in calls[0]
        )

    asyncio.run(run())
