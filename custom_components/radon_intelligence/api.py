"""Administrative data and control API. All physical starts require manual arming."""

import time

from homeassistant.exceptions import HomeAssistantError

from .analysis import replay
from .config_flow import pages, validate
from .reports import answer, enhance, payload, report
from .rules import MODES


def check(ok, message="Invalid request"):
    if not ok:
        raise HomeAssistantError(message)


async def execute(h, op, p, user):
    now = int(time.time())
    c = h.c
    db = h.db
    if op == "snapshot":
        return {
            **h.data,
            "preview": payload(h),
            "provider": c.get("provider") if c.get("consent") else None,
            "events": dict(list(h.events.items())[-60:]),
            "commissioned": c.get("commissioned", False),
            "threshold": c.get("target"),
            "sensitivity": c["sensitivity"],
            "mapping": h.map,
            "profile": c["profile"],
            "mode_options": MODES,
            "last_report": h.mem.get("last_report"),
        }
    if op == "ask":
        msg = answer(h, str(p.get("question", "summary"))[:400])
        if p.get("enhance") and user and "preview" in p:
            msg += " " + await enhance(h, "question", p["preview"])
        return {"text": msg}
    if op == "history":
        a = int(p.get("from", now - 7 * 86400))
        b = int(p.get("until", now))
        check(a < b <= now + 86400)
        points = [[t * 3600, r] for t, r in sorted(h.rows.items()) if a <= t * 3600 <= b]
        return {
            "points": points[:4500],
            "more": len(points) > 4500,
            "curves": {k: {j: v[-720:] for j, v in m.items()} for k, m in h.curves.items()},
        }
    if op == "compare":
        return {
            "models": {
                e: {
                    k: {i: v for i, v in m.items() if i not in ("fits", "cal", "keys")}
                    for k, m in a.get("models", {}).items()
                }
                for e, a in h.models.items()
            }
        }
    if op == "simulate":
        return await h.worker(replay, dict(h.rows), {**c, "mode": "Auto"})
    if op == "report":
        return await report(h, "summary")
    if op == "revoke":
        h.c["consent"] = False
        h.cached.clear()
        h.hass.config_entries.async_update_entry(
            h.entry,
            options={**dict(h.entry.options or h.entry.data), "consent": False, "auto_ai": False},
        )
        return {"external": False}
    if op == "records":
        k = p.get("kind", "report")
        check(k in ("event", "report", "run", "result", "usage", "summary"))
        return {"records": dict(list((await h.worker(db.get, k)).items())[-100:])}
    if op == "event":
        note = str(p.get("note", "")).strip()
        check(0 < len(note) <= 250)
        record = {"note": note}
        if "from" in p:
            check(0 < int(p["from"]) < int(p["until"]) <= now)
            record.update({"from": int(p["from"]), "until": int(p["until"])})
        await h.worker(db.put, "event", {now: record})
        h.events[now] = record
        if "from" in p:
            h.job(h.learn())
        return {"saved": True}
    if op == "relearn":
        room = p.get("room")
        check(not room or room in c["monitors"])
        h.job(h.learn(only=room))
        return {"queued": True}
    if op == "stop":
        async with h.lock:
            h.c["external"] = False
            if h.mem.get("experiment_until"):
                await h.finish_test("Cancelled")
            else:
                await h.disarm()
        await h.tick()
        return {"mode": c["mode"]}
    if op == "mode":
        mode = p.get("mode")
        check(mode in MODES)
        async with h.lock:
            if h.mem.get("experiment_until"):
                await h.finish_test("Mode changed")
            elif h.mem.get("armed"):
                await h.disarm()
            if mode in ("Auto", "Manual On", "Experiment", "Predictive Auto"):
                check(
                    user
                    and p.get("confirm") is True
                    and h.healthy
                    and c.get("commissioned")
                    and not c.get("external"),
                    "Commission and confirm before arming",
                )
                validate(c)
                check(
                    h.hass.states.is_state(c["switch"], "off"),
                    "Switch must be off and released by its owner",
                )
                check(
                    not any(
                        other is not h and other.c.get("switch") == c["switch"]
                        for other in h.homes.values()
                    ),
                    "Duplicate equipment target",
                )
                check(
                    h.hass.states.is_state(c["conflict"], "off")
                    and h.hass.states.is_state(c["fireplace"], "off"),
                    "Check fireplace and original controller",
                )
                check(h.target_valid(), "Switch identity changed or requires recommissioning")
                check("start" not in h.mem, "Unconfirmed previous run")
                if mode == "Experiment":
                    mins = int(p.get("minutes", 0))
                    check(
                        c["min_on"] <= mins <= c["max_on"]
                        and p.get("experiment")
                        in [
                            "Runtime",
                            "Delay",
                            "Rebound",
                            "Airflow",
                            "Moisture",
                            "Season",
                            "Pre-bedtime",
                            "Efficiency",
                        ]
                    )
                    check(
                        h.data["ventilation"]["permitted"] and not h.data["ventilation"]["demand"],
                        "An experiment needs fresh data, clear safeguards and no pending demand",
                    )
                    check(now - h.mem["stop"] >= c["min_off"] * 60, "Observe minimum off time")
                    h.experiment_points = []
                    h.mem.update(
                        experiment=p["experiment"],
                        experiment_until=now + 60 * mins,
                        before=h.data["home"]["value"],
                    )
                h.mem.pop("hold", None)
                h.mem["armed"] = True
            c["mode"] = mode
            await h.save()
        await h.tick()
        return {"mode": c["mode"]}
    if op == "archive_page":
        check(user)
        return await h.worker(db.page, p.get("cursor", ["", -1]))
    if op == "stage":
        check(user and not h.mem.get("armed") and p.get("confirm") is True)
        rows = p.get("rows", [])
        check(0 < len(rows) <= 500)
        offset = p.get("offset")
        if offset == 0:
            h.staging = (user, [], 0, now)
        staged = getattr(h, "staging", None)
        check(staged and staged[0] == user and len(staged[1]) == offset and now - staged[3] < 600)
        batch = await h.worker(db.encode, rows)
        size = staged[2] + sum(len(rec[2]) + 48 for rec in batch)
        check(size < db.budget and offset + len(rows) <= 250000)
        staged[1].extend(batch)
        h.staging = (user, staged[1], size, now)
        if getattr(h, "expiry", None):
            h.expiry.cancel()
        h.expiry = h.hass.loop.call_later(600, setattr, h, "staging", None)
        return {"count": len(staged[1])}
    if op == "export":
        check(user)
        data = {
            "schema": 1,
            "settings": {
                **dict(h.entry.options or h.entry.data),
                "commissioned": False,
                "external": False,
                "consent": False,
                "auto_ai": False,
            },
        }
        if p.get("full"):
            data["archive"] = await h.worker(db.export)
        return data
    if op in ("restore", "reset"):
        check(
            user
            and p.get("confirm") is True
            and not h.mem.get("armed")
            and not h.loading
            and not h.learn_lock.locked(),
            "Disarm and wait for learning to finish",
        )
        if op == "restore":
            obj = p["data"]
            check(obj.get("schema") == 1)
            opts = {
                **obj["settings"],
                "consent": False,
                "commissioned": False,
                "external": False,
                "auto_ai": False,
            }
            opts.pop("mode", None)
            allowed = {
                key: selector
                for name, screen in pages(opts).items()
                for key, (selector, default, _) in screen.items()
                if name != "rooms" or key == "units"
            }
            allowed["rooms"] = dict
            check(
                {
                    "rooms",
                    "monitors",
                    "name",
                    "profile",
                    "sensitivity",
                    "stale",
                    "units",
                    "lookback",
                    "budget",
                    "target",
                    "band",
                    "watts",
                    "advanced",
                }
                <= set(opts)
            )
            opts.pop("target_registry_id", None)
            check(set(opts) <= set(allowed))
            for key, value in opts.items():
                opts[key] = allowed[key](value)
            validate(opts)
            check(
                set(opts["monitors"]) == set(opts["rooms"])
                and all(h.hass.states.get(e) for e in opts["monitors"]),
                "Remap all missing monitors",
            )
            if "archive" in obj or "staged_count" in p:
                if "staged_count" in p:
                    staged = getattr(h, "staging", None)
                    check(
                        staged
                        and staged[0] == user
                        and len(staged[1]) == p["staged_count"]
                        and now - staged[3] < 600
                    )
                    h.staging = None
                    await h.worker(db.replace, staged[1])
                else:
                    await h.worker(db.restore, obj["archive"])
                h.mem = {"armed": False, "installed": now // 3600, "alerts": h.alerts}
            h.hass.config_entries.async_update_entry(h.entry, options=opts)
            h.hass.config_entries.async_schedule_reload(h.id)
        else:
            what = p.get("kind")
            check(what in ["forecast", "ventilation", "usage", "history", "all"])
            kinds = {
                "forecast": ["issue", "summary"],
                "ventilation": ["result", "run", "model"],
                "usage": ["usage"],
                "history": ["hour", "model"],
                "all": [
                    "hour",
                    "model",
                    "issue",
                    "summary",
                    "report",
                    "weather",
                    "event",
                    "usage",
                    "result",
                    "run",
                    "detail",
                    "state",
                ],
            }[what]
            await h.worker(db.reset, kinds)
            if what == "all":
                h.mem = {
                    "installed": now // 3600,
                    "armed": False,
                    "alerts": h.alerts,
                    "mapping": h.dbkey,
                }
                h.hass.config_entries.async_update_entry(
                    h.entry,
                    options={
                        **dict(h.entry.data),
                        "commissioned": False,
                        "external": False,
                        "consent": False,
                        "auto_ai": False,
                    },
                )
            h.hass.config_entries.async_schedule_reload(h.id)
        return {"reload": True}
    raise HomeAssistantError("Unknown operation")
