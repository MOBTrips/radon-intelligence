"""Run in a fresh process. All config and recorded states belong to a temporary Core."""

import asyncio
import json
import logging
import shutil
import sqlite3
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

from homeassistant import bootstrap, core, loader
from homeassistant.components.recorder import get_instance
from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import entity_registry as er

DOMAIN = "radon_intelligence"


async def wizard(manager, res, name):
    while res["type"] == "form":
        step = res["step_id"]
        assert not res["errors"], (step, res["errors"])
        inputs = {}
        for field in res["data_schema"].schema:
            if hasattr(field, "default") and callable(field.default):
                inputs[str(field)] = field.default()
        if step in ("user", "init"):
            inputs.update(name=name, advanced=True)
        if step == "monitors":
            inputs["monitors"] = ["sensor.test_radon"] + (
                ["sensor.second_radon"] if name == "Other" else []
            )
        res = await manager.async_configure(res["flow_id"], inputs)
    assert res["type"] == "create_entry", res
    return res.get("result")


async def run(tmp):
    bootstrap.DEFAULT_INTEGRATIONS = {
        "frontend",
        "sensor",
        "binary_sensor",
        "button",
        "automation",
        "script",
        "zone",
        "person",
        "backup",
    }
    hass = core.HomeAssistant(tmp)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    cfg = {
        "homeassistant": {
            "name": "Lab",
            "latitude": 0.0,
            "longitude": 0.0,
            "elevation": 1,
            "time_zone": "UTC",
            "unit_system": "metric",
            "country": "US",
        },
        "http": {"server_host": "127.0.0.1", "server_port": 18129},
        "frontend": {},
        "recorder": {},
    }
    try:
        assert await bootstrap.async_from_config_dict(cfg, hass)
        await hass.async_start()
        hass.states.async_set(
            "sensor.test_radon",
            "1.2",
            {"unit_of_measurement": "pCi/L", "state_class": "measurement", "device_class": "radon"},
        )
        import math
        from datetime import UTC, datetime, timedelta

        from homeassistant.components.recorder.statistics import (
            StatisticMeanType,
            async_import_statistics,
        )

        stamp = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        async_import_statistics(
            hass,
            {
                "source": "recorder",
                "statistic_id": "sensor.test_radon",
                "unit_class": None,
                "name": None,
                "unit_of_measurement": "pCi/L",
                "mean_type": StatisticMeanType.ARITHMETIC,
                "has_sum": False,
            },
            [
                {
                    "start": stamp - timedelta(hours=i),
                    "mean": 1 + math.sin(i * 0.2) * 0.3,
                    "min": 0.5,
                    "max": 2.0,
                }
                for i in range(1, 1001)
            ],
        )
        await get_instance(hass).async_block_till_done()
        ce = hass.config_entries

        async def new(name):
            flow = await ce.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
            entry = await wizard(ce.flow, flow, name)
            await hass.async_block_till_done()
            assert entry.state.value == "loaded", entry.state
            return entry

        from homeassistant.components.automation.config import async_validate_config_item
        from homeassistant.components.blueprint import BLUEPRINT_SCHEMA
        from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
        from homeassistant.util.yaml import load_yaml

        for path in [
            *Path("blueprints").glob("*.yaml"),
            *Path("private").glob("*_reports.yaml"),
        ]:
            bp = Blueprint(load_yaml(str(path)), schema=BLUEPRINT_SCHEMA)
            values = {
                "home": "01J00000000000000000000000",
                "destinations": ["notify.test"],
                "speakers": ["media_player.test"],
            }
            instance = BlueprintInputs(
                bp,
                {
                    "use_blueprint": {
                        "path": path.name,
                        "input": {k: v for k, v in values.items() if k in bp.inputs},
                    }
                },
            )
            instance.validate()
            await async_validate_config_item(hass, "automation", instance.async_substitute())
            print("Blueprint PASS", path.stem)
        entry = await new("Lab")
        for _ in range(100):
            if entry.runtime_data.status == "Evaluated" and not entry.runtime_data.loading:
                break
            await asyncio.sleep(0.1)
        await entry.runtime_data.tick()
        print("History", len(entry.runtime_data.rows))
        assert len(entry.runtime_data.rows) == 1000
        print("Status", entry.runtime_data.status)
        assert entry.runtime_data.healthy
        assert entry.runtime_data.data["home"]["value"] == 1.2
        all_entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        print("Entities", len(all_entities))
        assert len(all_entities) > 35
        assert all("radon_intelligence" in entity.labels for entity in all_entities)
        assert entry.runtime_data.status == "Evaluated"

        def volume():
            with sqlite3.connect(Path(tmp) / "home-assistant_v2.db") as con:
                count = con.execute("select count(*) from states").fetchone()[0]
                return (count, len(zlib.compress(con.serialize())))

        rec = get_instance(hass)
        await rec.async_block_till_done()
        start = await hass.async_add_executor_job(volume)
        lab = entry.runtime_data
        import random

        from homeassistant.helpers.dispatcher import async_dispatcher_send

        rng = random.Random(1337)
        for i in range(96):
            room = lab.data["rooms"]["sensor.test_radon"]
            for prediction in room["forecast"].values():
                prediction["value"] = round(rng.random() * 2, 3)
            room["value"] = round(rng.random() * 2, 3)
            room["averages"] = {
                k: {"value": round(rng.random() * 2, 3)} for k in ("24h", "7d", "30d", "90d")
            }
            for k in ("home",):
                lab.data[k]["value"] = room["value"]
                lab.data[k]["peak"] = room["forecast"]["6"]["value"]
            async_dispatcher_send(hass, lab.signal)
            await asyncio.sleep(0.001)
        await rec.async_block_till_done()
        end = await hass.async_add_executor_job(volume)
        print(
            "96 synthetic updates, Recorder states and compressed byte delta",
            end[0] - start[0],
            end[1] - start[1],
        )
        assert end[0] - start[0] < 2000
        await lab.tick()
        a = await hass.services.async_call(
            DOMAIN, "manage", {"operation": "snapshot"}, blocking=True, return_response=True
        )
        assert a["home"]["count"] == 1
        json.dumps(a, allow_nan=False)
        await hass.services.async_call(
            DOMAIN, "manage", {"operation": "relearn"}, blocking=True, return_response=True
        )
        from custom_components.radon_intelligence.diagnostics import (
            async_get_config_entry_diagnostics,
        )

        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        assert "sensor.test" not in str(diagnostics) and "Lab" not in str(diagnostics)
        hass.states.async_set("sensor.test_radon", "4.2", {"unit_of_measurement": "pCi/L"})
        await asyncio.sleep(0.1)
        assert entry.runtime_data.data["rooms"]["sensor.test_radon"]["severity"] == 3
        await wizard(ce.options, await ce.options.async_init(entry.entry_id), "Lab")
        await hass.async_block_till_done()
        assert await ce.async_reload(entry.entry_id)
        assert entry.runtime_data.data["rooms"]["sensor.test_radon"]["severity"] == 3
        hass.states.async_set("sensor.second_radon", "74", {"unit_of_measurement": "Bq/m³"})
        other = await new("Other")
        assert (
            len(other.runtime_data.c["rooms"]) == 2
            and other.runtime_data.data["rooms"]["sensor.second_radon"]["value"] == 2
        )
        assert entry.runtime_data.db.path != other.runtime_data.db.path
        assert await ce.async_unload(other.entry_id)
        lab = entry.runtime_data
        from homeassistant.exceptions import HomeAssistantError

        from custom_components.radon_intelligence.api import execute
        from custom_components.radon_intelligence.coordinator import sources

        try:
            await execute(lab, "mode", {"mode": "Manual On", "confirm": True}, "lab-user")
        except HomeAssistantError:
            pass
        else:
            raise AssertionError("Uncommissioned switch accepted")
        target = er.async_get(hass).async_get_or_create(
            "switch", "test", "vent", suggested_object_id="lab_vent"
        )
        hass.states.async_set(target.entity_id, "off")
        lab.c.update(
            switch=target.entity_id,
            target_registry_id=target.id,
            commissioned=True,
            power="sensor.watts",
            require_blower=True,
            airflow="sensor.airflow",
            humidity="sensor.rh",
            temperature="sensor.temp",
            outside_temperature="sensor.outdoor",
            outside_humidity="sensor.outdoor_rh",
            aqi="sensor.aqi",
            rain="binary_sensor.rain",
            fireplace="binary_sensor.fireplace",
            conflict="binary_sensor.original",
            moisture=True,
            rain_block=True,
        )
        for sensor, v, u in [
            ("watts", 0, "W"),
            ("airflow", 500, "CFM"),
            ("rh", 45, "%"),
            ("temp", 21, "°C"),
            ("outdoor", 10, "°C"),
            ("outdoor_rh", 40, "%"),
            ("aqi", 21, ""),
        ]:
            hass.states.async_set("sensor." + sensor, str(v), {"unit_of_measurement": u})
        for name in ("rain", "fireplace", "original"):
            hass.states.async_set("binary_sensor." + name, "off")
        lab.map = sources(lab.c)
        commands = []

        async def fake_switch(call):
            assert call.data["entity_id"] == target.entity_id
            commands.append(call.service)
            hass.states.async_set(target.entity_id, call.service[5:], context=call.context)

        for command in ("turn_on", "turn_off"):
            hass.services.async_register("switch", command, fake_switch)
        lab.mem["stop"] = 0
        await lab.tick()
        assert not lab.data["ventilation"]["external_ready"]
        lab.c["external"] = True
        await lab.tick()
        assert lab.data["ventilation"]["external_ready"] and not commands
        try:
            await execute(lab, "mode", {"mode": "Auto", "confirm": True}, "lab-user")
        except HomeAssistantError:
            pass
        else:
            raise AssertionError("Allowed competing control")
        lab.c["external"] = False
        await execute(lab, "mode", {"mode": "Auto", "confirm": True}, "lab-user")
        assert commands == ["turn_on"], (commands, lab.data["ventilation"])
        hass.states.async_set("binary_sensor.fireplace", "on")
        await lab.tick()
        assert commands == ["turn_on", "turn_off"]
        await execute(lab, "stop", {}, None)
        hass.states.async_set("binary_sensor.fireplace", "off")
        await lab.tick()
        await lab.tick()
        assert commands == ["turn_on", "turn_off"] and not lab.mem["armed"]
        print("Simulated ownership and fireplace lockout PASS")
        for _ in range(100):
            if not lab.loading and not lab.learn_lock.locked():
                break
            await asyncio.sleep(0.1)
        export = await execute(lab, "export", {"full": True}, "lab-user")
        assert not export["settings"]["consent"] and not export["settings"]["commissioned"]
        assert len(export["archive"]) >= 1000
        records = export.pop("archive")
        cursor = ["", -1]
        offset = 0
        while cursor:
            page = await execute(lab, "archive_page", {"cursor": cursor}, "lab-user")
            reply = await execute(
                lab, "stage", {"confirm": True, "rows": page["rows"], "offset": offset}, "lab-user"
            )
            offset += len(page["rows"])
            assert offset == reply["count"]
            cursor = page["next"]
        assert offset == len(records)
        result = await execute(
            lab, "restore", {"confirm": True, "data": export, "staged_count": offset}, "lab-user"
        )
        await hass.async_block_till_done()
        assert result["reload"] and entry.state.value == "loaded"
        assert not entry.runtime_data.c["consent"] and not entry.runtime_data.mem["armed"]
        assert len(await entry.runtime_data.worker(entry.runtime_data.db.get, "hour")) >= 1000
        print("Archive round trip PASS")
        assert await ce.async_unload(entry.entry_id)
        print("CORE PASS")
    finally:
        await hass.async_stop(force=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    with tempfile.TemporaryDirectory() as tmp:
        if len(sys.argv) > 1:
            with zipfile.ZipFile(sys.argv[1]) as z:
                z.extractall(tmp)
        else:
            shutil.copytree("custom_components", Path(tmp) / "custom_components")
        asyncio.run(asyncio.wait_for(run(tmp), 90))
