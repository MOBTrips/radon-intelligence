import asyncio
import sqlite3
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from custom_components.radon_intelligence.analysis import analyze, replay
from custom_components.radon_intelligence.archive import Archive
from custom_components.radon_intelligence.learning import effects
from custom_components.radon_intelligence.reports import enhance
from custom_components.radon_intelligence.rules import control


def test_match():
    rows = {}
    for i in range(40):
        for hour in range(24):
            active = i % 2 == 0 and 7 <= hour <= 10
            rows[i * 24 + hour] = {
                "sensor.x": 1 if active else 2,
                "power": 100 if active else 0,
                "co2": 500,
                "wind": 1,
                "humidity": 40,
            }
    info = effects(rows, "sensor.x", 10)
    assert info["3+"]["n"] >= 12 and info["3+"]["evidence"] == "lower"
    assert not effects(rows, "sensor.x", 10, 24)
    assert replay(rows, {"monitors": ["sensor.x"]})["hours"] == 960


def test_occupancy():
    rows = {i: {"sensor.x": 1 + i / 100} for i in range(24)}
    c = {
        "rooms": {"sensor.x": {"window": 1, "floor": "Ground"}},
        "profile": "Balanced",
        "sleep": True,
        "bed": 21,
        "wake": 7,
    }

    def stats():
        return analyze(rows, c, 86400, 0, ZoneInfo("UTC"))["sensor.x"]

    assert stats()["occupied_hours"] == 10
    c["occupancy"] = "binary_sensor.missing"
    assert stats()["occupied"] is None
    rows[3]["occupancy"] = 1
    assert stats()["occupied_hours"] == 1


def test_model_recovery_and_daily(tmp_path):
    d = Archive(tmp_path, "data")
    d.init()
    old = {"e": {"models": {}}}
    d.put("model", {1: old, 2: old})
    with sqlite3.connect(d.path) as cx:
        cx.execute("update log set v=? where k='model' and t=2", (b"bad",))
    assert d.latest_model() == old
    d.put("hour", {86401: {"e": 4}})
    d.daily(172800, ["e"], 2)
    assert d.get("summary")[86400]["measurements"]["e"] == [1, 4, 4]


def test_cap(tmp_path):
    import random

    d = Archive(tmp_path, "a", 1)
    d.init()
    d.put("detail", {i: {"random": random.Random(i).randbytes(700).hex()} for i in range(900)})
    assert d.size() < 1_000_000
    d.put("state", {0: {"level": 3}})
    assert d.get("state")[0]["level"] == 3


@pytest.mark.parametrize("mode", ["Off", "Vacation", "Maintenance"])
def test_locked(mode):
    r = control(900, {"mode": mode, "rain_block": False, "moisture": False}, {}, {}, [3])
    assert r["demand"] and not r["request"] and mode in r["block"]


@pytest.mark.parametrize(
    "response", [None, {"data": '{"volume":"loud"}'}, {"data": '["turn_on", "9999"]'}]
)
def test_bad_ai(tmp_path, response):
    async def run():
        async def call(*args, **kw):
            if response is None:
                raise TimeoutError
            return response

        db = Archive(tmp_path, "a")
        db.init()
        h = SimpleNamespace(
            c={"consent": True, "provider": "ai_task.local", "share": ["environment"]},
            data={"environment": {"wind": 4}},
            healthy=True,
            worker=asyncio.to_thread,
            db=db,
            ai_lock=asyncio.Lock(),
            cached={},
            sent={},
            hass=SimpleNamespace(services=SimpleNamespace(async_call=call)),
        )
        assert await enhance(h, "query") == ""

    asyncio.run(run())


def test_schedule_and_duration():
    from custom_components.radon_intelligence.rules import normalize, supported_minutes

    c = {"max_on": 60, "min_on": 15, "rain_block": False, "moisture": False}
    long_run = {"3+": {"evidence": "lower"}, "2": {"evidence": "lower"}}
    assert supported_minutes(long_run, c) is None
    assert supported_minutes({**long_run, "1": {"evidence": "lower"}}, c) == 60
    for key in ("prepare", "minimum"):
        assert normalize(key, "off") == 0
        assert normalize(key, "on") == 1
        assert control(900, c, {}, {key: normalize(key, "on")}, [1], benefit=True)["request"]


def test_scoring_uses_room_profile():
    from custom_components.radon_intelligence.archive import score_live

    row = [1, [1] * 5, [], [None] * 5, [None] * 5]
    scores, _ = score_live({0: {"a": row, "b": row}}, {3600: {"a": 2, "b": 2}}, {"a": 1.5, "b": 3})
    assert scores["a"]["1"]["miss"] == 1
    assert scores["b"]["1"]["miss"] == 0


def test_target_review_is_advisory():
    from custom_components.radon_intelligence.analysis import review_target

    c = {"window": 1, "target": 1.65, "band": 0.15}
    values = {i * 3: 1.75 if i % 2 == 0 else 2.1 for i in range(600)}
    assert review_target(values, c)["consider"] and c["target"] == 1.65
    assert review_target(values, dict(c, window=24)) is None
    assert review_target({k: 1 for k in values}, c) is None
