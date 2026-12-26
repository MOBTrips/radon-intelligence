"""Entry-scoped observation, work scheduling and the single equipment writer."""

import asyncio
import hashlib
import json
import logging
import os
import sqlite3
import time
from datetime import UTC, datetime, timedelta
from statistics import mean

from homeassistant.components import persistent_notification
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Context, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util

from .analysis import analyze, energy, project
from .archive import Archive, issued, score_live
from .rules import (
    DOMAIN,
    GUARDS,
    HORIZONS,
    LEVELS,
    ROLES,
    SPEED,
    alert,
    command,
    control,
    normalize,
    supported_minutes,
    thresholds,
)

_LOGGER = logging.getLogger(__name__)


def sources(c):
    mapping = {s: s for s in c["monitors"]}
    mapping.update({k: c[k] for k in [*ROLES, *GUARDS, "minimum", "prepare"] if c.get(k)})
    mapping.update(c.get("extra", {}))
    for eid, r in c["rooms"].items():
        for role, entity in {
            **c.get("floor_inputs", {}).get(r["floor"], {}),
            **r.get("inputs", {}),
        }.items():
            mapping[eid + ":" + role] = entity
    return mapping


def combine(rows, weather):
    for t, d in weather.items():
        h = t // 3600
        if h in rows:
            rows[h].update(d)
    return rows


def forecast_weather(reply, c, now, temp_unit, wind_unit):
    data = {}
    for w in reply.get(c["weather"], {}).get("forecast", []):
        stamp = dt_util.parse_datetime(w.get("datetime", ""))
        if not stamp or stamp.tzinfo is None:
            continue
        h = int(stamp.timestamp() // 3600 - now // 3600)
        if h in HORIZONS:
            for role, k, u in (
                ("outside_temperature", "temperature", temp_unit),
                ("outside_humidity", "humidity", "%"),
                ("wind", "wind_speed", wind_unit),
                ("probability", "precipitation_probability", "%"),
            ):
                n = normalize(role, w.get(k), u)
                if n is not None:
                    data[f"wx{h}_{role}"] = round(n, 3)
    return data


def summarize(rooms):
    valid = {k: r for k, r in rooms.items() if r["value"] is not None}
    high = max(valid, key=lambda k: valid[k]["value"], default=None)
    return {
        "count": len(valid),
        "total": len(rooms),
        "highest": valid[high]["name"] if high else None,
        "value": valid[high]["value"] if high else None,
        "peak": max((r["peak"] for r in valid.values() if "peak" in r), default=None),
        "shared_rise": sum(r.get("rising", False) for r in valid.values()) >= 2,
    }


class Home:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.id = entry.entry_id
        self.c = dict(entry.options or entry.data)
        self.c.update(self.c.get("extra", {}))
        self.c["mode"] = "Monitor Only"
        self.map = sources(self.c)
        self.db = Archive(
            hass.config.path("radon_intelligence"), self.id, self.c.get("budget", 100)
        )
        self.signal = DOMAIN + "_" + self.id
        self.homes = hass.data[DOMAIN]
        self.tz = dt_util.get_default_time_zone()
        if self.c["units"] == "Auto":
            s = hass.states.get(self.c["monitors"][0])
            self.c["units"] = (
                "Bq/m³"
                if s and str(s.attributes.get("unit_of_measurement")).lower().startswith("bq")
                else "pCi/L"
            )
        self.worker = hass.async_add_executor_job
        self.models = {}
        self.mem = {}
        self.rows = {}
        self.data = {}
        self.performance = {}
        self.curves = {}
        self.weather = {}
        self.jobs = set()
        self.lock = asyncio.Lock()
        self.learn_lock = asyncio.Lock()
        self.healthy = False
        self.closed = False
        self.loading = False
        self.training = False
        self.pending = None
        self.cached = {}
        self.last_issue = 0
        self.status = "Initializing"
        self.storage = {}
        self.api_lock = asyncio.Lock()
        self.ai_lock = asyncio.Lock()
        self.sent = {}
        self.forecasts = {}
        self.written = 0
        self.contexts = {}
        self.watch = {eid: thresholds({**self.c, **m})[0] for eid, m in self.c["rooms"].items()}
        self.state_generation = 0
        self.alerts = {}
        self.experiment_points = []
        self.dbkey = hashlib.sha256(
            json.dumps(
                [self.map, self.c["rooms"], self.c.get("weather"), self.c.get("lookback")],
                sort_keys=True,
            ).encode()
        ).hexdigest()

    def job(self, coro):
        task = self.entry.async_create_background_task(self.hass, coro, "Radon Intelligence")
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        return task

    async def start(self):
        c = self.c
        try:
            try:
                await self.worker(self.db.init)
            except sqlite3.DatabaseError as exc:
                if getattr(exc, "sqlite_errorcode", 0) not in (
                    sqlite3.SQLITE_CORRUPT,
                    sqlite3.SQLITE_NOTADB,
                ):
                    raise
                quarantine = str(self.db.path) + ".damaged-" + str(int(time.time()))
                await self.worker(os.replace, self.db.path, quarantine)
                await self.worker(self.db.init)
                self.notify(
                    "repair",
                    "Quarantined unreadable archive. Review the damaged copy. Rebuilding from Recorder.",
                )
            self.healthy = True
            self.mem = (await self.worker(self.db.get, "state")).get(0, {})
            if self.mem.get("mapping") != self.dbkey:
                if self.mem.get("mapping"):
                    await self.worker(
                        self.db.reset, ["hour", "issue", "weather", "model", "detail"]
                    )
                self.mem = {"mapping": self.dbkey}
            self.alerts = self.mem.setdefault("alerts", {})
            self.models = await self.worker(self.db.latest_model)
        except Exception:
            self.healthy = False
            _LOGGER.exception("Archive unavailable, continuing measured monitoring")
        now = int(time.time())
        self.mem.setdefault("installed", now // 3600)
        self.mem["stop"] = now
        if self.mem.pop("start", None) is not None:
            self.mem["hold"] = "Interrupted run. Check the switch and acknowledge"
            self.notify("restart", self.mem["hold"])
        self.mem.pop("experiment_until", None)
        self.mem["armed"] = False
        self.mem["mapping"] = self.dbkey
        self.events = await self.worker(self.db.get, "event") if self.healthy else {}
        self.data = {"rooms": {}}
        ids = set(self.map.values()) | {c.get("switch"), c.get("weather")}
        ids.discard(None)
        self.entry.async_on_unload(async_track_state_change_event(self.hass, ids, self.changed))
        self.entry.async_on_unload(
            async_track_time_interval(self.hass, self.tick, timedelta(seconds=30))
        )
        self.entry.async_on_unload(
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self.shutdown)
        )
        await self.tick()
        if self.healthy:
            self.job(self.history())
        else:
            self.status = "Storage unavailable"

    @callback
    def changed(self, event):
        if self.closed:
            return
        self.state_generation += 1
        if event.data["entity_id"] == self.c.get("switch"):
            s = event.data["new_state"]
            old = event.data.get("old_state")
            transition = not s or not old or s.state != old.state
            if (
                transition
                and self.mem.get("armed")
                and (not s or self.contexts.pop(s.context.id, None) != s.state)
            ):
                self.mem["hold"] = "External switch change"
                self.mem["armed"] = False
                self.mem.pop("start", None)
        if not self.pending or self.pending.done():
            self.pending = self.job(self.tick())

    async def shutdown(self, *_):
        self.closed = True
        if getattr(self, "expiry", None):
            self.expiry.cancel()
        self.staging = None
        for task in list(self.jobs):
            task.cancel()
        await asyncio.gather(*self.jobs, return_exceptions=True)
        async with self.lock:
            await self.disarm()
            await self.save()

    async def save(self):
        if self.healthy:
            try:
                await self.worker(self.db.put, "state", {0: json.loads(json.dumps(self.mem))})
            except Exception:
                _LOGGER.exception("Cannot persist state")
                self.healthy = False
                self.mem["hold"] = "Storage failure"

    def snapshot(self, now):
        vals = {}
        age = {}
        for key, eid in self.map.items():
            state = self.hass.states.get(eid)
            if (
                not state
                or state.state in ("unknown", "unavailable")
                or state.attributes.get("restored")
            ):
                continue
            seconds = max(0, int(now - state.last_reported.timestamp()))
            age[key] = seconds
            role = "radon" if key in self.c["monitors"] else key.split(":")[-1]
            max_age = self.c["stale"] * 60
            if role in ("power", "airflow") and (self.mem.get("armed") or self.c.get("external")):
                max_age = min(max_age, 300)
            if seconds > max_age and state.domain not in (
                "input_boolean",
                "schedule",
                "automation",
            ):
                continue
            n = normalize(role, state.state, state.attributes.get("unit_of_measurement"))
            if n is not None:
                vals[key] = n
        if self.c.get("weather"):
            w = self.hass.states.get(self.c["weather"])
            if (
                w
                and w.state not in ("unknown", "unavailable")
                and now - w.last_reported.timestamp() < self.c["stale"] * 60
            ):
                if w.state in (
                    "rainy",
                    "pouring",
                    "hail",
                    "lightning",
                    "lightning-rainy",
                    "snowy-rainy",
                ):
                    vals["rain"] = 1
                elif "rain" not in self.c:
                    vals["rain"] = 0
        return vals, age

    async def history(self, refresh=False):
        if self.loading:
            return
        self.loading = True
        try:
            now = int(time.time())
            end = now // 3600
            c = self.c
            units = {
                s: v.attributes.get("unit_of_measurement")
                for s in self.map.values()
                if (v := self.hass.states.get(s))
            }
            ids = {eid for eid in units if eid.startswith("sensor.")}
            if not refresh:
                self.rows = {
                    t // 3600: r for t, r in (await self.worker(self.db.get, "hour")).items()
                }
                combine(self.rows, await self.worker(self.db.get, "weather"))
            first = {
                "All": c.get("retention", {}).get("hour", 1825) * 24,
                "12 months": 8784,
                "6 months": 4392,
                "Installation": max(0, end - self.mem["installed"]),
            }[c["lookback"]]
            first = min(first, c.get("retention", {}).get("hour", 1825) * 24)
            start = end - first
            if refresh:
                start = max(start, max(self.rows, default=end - 2) - 1)
            while end > start and ids and not self.closed:
                low = max(start, end - 336)
                if not refresh and all(i in self.rows for i in range(low, end)):
                    end = low
                    continue
                raw = await get_instance(self.hass).async_add_executor_job(
                    statistics_during_period,
                    self.hass,
                    datetime.fromtimestamp(low * 3600, UTC),
                    datetime.fromtimestamp(end * 3600, UTC),
                    ids,
                    "hour",
                    None,
                    {"mean"},
                )
                batch = {}
                for key, eid in self.map.items():
                    for s in raw.get(eid, []):
                        t = int(s["start"] // 3600)
                        if not low <= t < end:
                            continue
                        v = normalize(
                            "radon" if key in c["monitors"] else key.split(":")[-1],
                            s.get("mean"),
                            units.get(eid),
                        )
                        if v is not None:
                            batch.setdefault(t, {})[key] = round(v, 5)
                for t, r in batch.items():
                    self.rows[t] = {**self.rows.get(t, {}), **r}
                if batch:
                    await self.worker(self.db.put, "hour", {t * 3600: self.rows[t] for t in batch})
                if not refresh:
                    self.status = f"Imported {len(self.rows)} hours"
                end = low
                await asyncio.sleep(0.03)
            self.rows = {t: r for t, r in self.rows.items() if t >= now // 3600 - first - 1}
            for ts, r in (
                await self.worker(self.db.get, "detail", now - (2 if refresh else 30) * 86400)
            ).items():
                if ts // 3600 in self.rows:
                    for key in (
                        "opening",
                        "occupancy",
                        "minimum",
                        "prepare",
                        "smoke",
                        "rain",
                        "heating",
                        "cooling",
                        "fan",
                        "intake",
                        "exhaust",
                        "hvac_mode",
                    ):
                        if key in r:
                            self.rows[ts // 3600][key] = r[key]
                    for key, value in r.items():
                        if key.endswith(":occupancy"):
                            self.rows[ts // 3600][key] = value
            combine(self.rows, await self.worker(self.db.get, "weather", now - 86400 * 2))
            await self.learn(
                retrain=not refresh
                or now - self.mem.get("trained", 0)
                >= (604800 if c["profile"] == "Lightweight" else 86400)
            )
            await self.scores(now)
            day = now // 86400
            if day != self.mem.get("summary_day"):
                await self.worker(self.db.daily, now, c["monitors"], self.watch)
                self.mem["summary_day"] = day
            self.storage = await self.worker(self.db.maintenance, now, c.get("retention", {}))
            if self.storage["warning"] and self.mem.get("warned") != day:
                self.notify("storage", "Storage threshold reached. Review retention.")
                self.mem["warned"] = day
            if now - self.mem.get("backup_check", 0) > 86400:
                await self.check_backup(now)
            self.mem["history"] = now
        except Exception:
            self.mem["history"] = int(time.time()) - 3300
            self.status = "History unavailable • retrying"
            _LOGGER.exception("History load failed")
        finally:
            self.loading = False

    async def check_backup(self, now):
        self.mem["backup_check"] = now
        if "backup" not in self.hass.config.components:
            return
        try:
            from homeassistant.components.backup import async_get_manager

            async with asyncio.timeout(20):
                snapshots, _ = await async_get_manager(self.hass).async_get_backups()
            latest = max(
                (s for s in snapshots.values() if s.with_automatic_settings),
                key=lambda s: s.date,
                default=None,
            )
            if latest:
                gb = max((a.size for a in latest.agents.values()), default=0) / 1e9
                self.mem["backup_gb"] = round(gb, 3)
                if gb >= 3.5:
                    self.notify(
                        "backup",
                        ("High priority" if gb >= 4.5 else "Warning" if gb >= 4 else "Advisory")
                        + f" • whole backup {gb:.2f} GB",
                    )
        except Exception:
            _LOGGER.debug("Backup size unavailable", exc_info=True)

    async def scores(self, now):
        def evaluate():
            issues = self.db.get("issue", now - 30 * 86400)
            actuals = {k: {r: a[0] for r, a in d.items()} for k, d in issues.items()}
            return score_live(issues, actuals, self.watch)

        self.performance, self.curves = await self.worker(evaluate)

    async def learn(self, retrain=True, only=None):
        from .rules import averages

        async with self.learn_lock:
            now = int(time.time())
            c = self.c
            excludes = [d for d in self.events.values() if "from" in d]
            rows = {
                t: r
                for t, r in self.rows.items()
                if not any(d["from"] <= t * 3600 < d["until"] for d in excludes)
            }
            compare = (
                now - self.mem.get("compare", 0)
                >= {"Advanced": 86400, "Balanced": 604800, "Lightweight": 2592000}[c["profile"]]
            )

            def build():
                if retrain:
                    return analyze(
                        rows, c, now, self.mem["installed"], self.tz, self.models, compare, only
                    )
                return {
                    e: {
                        **self.models.get(e, {}),
                        "averages": averages(
                            {t: r[e] for t, r in rows.items() if e in r},
                            now // 3600,
                            m["window"],
                            self.mem["installed"],
                        ),
                    }
                    for e, m in c["rooms"].items()
                }

            self.status = "Learning" if retrain else "Refreshing"
            new = await self.worker(build)
            if retrain:
                self.mem["trained"] = now
                if compare:
                    self.mem["compare"] = now
                await self.worker(self.db.put, "model", {now: {**self.models, **new}})
            self.models.update(new)
            self.status = (
                "Evaluated"
                if any(m.get("models") for m in self.models.values())
                else "Gathering history"
            )
            # Keep the issued forecast unchanged until the next scheduled slot.
            self.mem["energy"] = await self.worker(
                energy,
                {t: r for t, r in rows.items() if t >= now // 3600 - 720},
                c.get("watts", 10),
                c.get("price", 0),
            )

    async def fetch_weather(self, now):
        try:
            eid = self.c["weather"]
            w = self.hass.states.get(eid)
            if not w:
                return
            async with asyncio.timeout(20):
                r = await self.hass.services.async_call(
                    "weather",
                    "get_forecasts",
                    {"entity_id": eid, "type": "hourly"},
                    blocking=True,
                    return_response=True,
                )
            self.weather = forecast_weather(
                r,
                self.c,
                now,
                w.attributes.get("temperature_unit"),
                w.attributes.get("wind_speed_unit"),
            )
            if self.weather:
                await self.worker(self.db.put, "weather", {now: self.weather})
        except Exception:
            self.weather = {}
            _LOGGER.debug("No hourly forecast available", exc_info=True)

    def notify(self, key, text):
        self.hass.bus.async_fire(
            DOMAIN + "_notice", {"entry_id": self.id, "kind": key, "message": text}
        )
        if self.c.get("notifications"):
            persistent_notification.async_create(
                self.hass,
                text,
                title=self.entry.title + " · Radon Intelligence",
                notification_id=self.signal + key,
            )

    def target_valid(self):
        eid = self.c.get("switch")
        reg = er.async_get(self.hass).async_get(eid) if eid else None
        return bool(reg and reg.id == self.c.get("target_registry_id"))

    async def drive(self, action):
        """Only called after a positive arm. An unknown switch is never toggled blindly."""
        now = int(time.time())
        mem = self.mem
        if not self.target_valid():
            mem["armed"] = False
            mem["hold"] = "Switch identity changed. Check equipment"
            self.notify("fault", mem["hold"])
            return
        ctx = Context()
        self.contexts = {ctx.id: action.removeprefix("turn_")}
        if action == "turn_on":
            generation = self.state_generation
            mem["start"] = now
            mem["starts"] = [t for t in mem.get("starts", []) if t > now - 3600] + [now]
            await self.save()
            if (
                self.closed
                or self.state_generation != generation
                or not self.healthy
                or not mem.get("armed")
                or mem.get("hold")
                or not self.hass.states.is_state(self.c["switch"], "off")
            ):
                mem.pop("start", None)
                return
        try:
            async with asyncio.timeout(12):
                await self.hass.services.async_call(
                    "switch", action, {"entity_id": self.c["switch"]}, blocking=True, context=ctx
                )
            if action == "turn_off":
                state = self.hass.states.get(self.c["switch"])
                if not state or state.state != "off":
                    mem["hold"] = "Stop unconfirmed. Check switch"
                    self.notify("fault", mem["hold"])
                    return
                duration = now - mem.pop("start", now)
                mem["runs"] = [i for i in mem.get("runs", []) if i[0] > now - 86400] + [
                    [now, duration]
                ]
                mem["stop"] = now
                await self.worker(self.db.put, "run", {now: {"seconds": duration}})
        except Exception:
            mem["hold"] = "Command failed. Check equipment"
            self.notify("fault", mem["hold"])
            _LOGGER.exception("Ventilation command failed")
        await self.save()

    async def disarm(self):
        if self.mem.get("armed") and "start" in self.mem:
            s = self.hass.states.get(self.c["switch"])
            if s and s.state == "on":
                await self.drive("turn_off")
        self.mem["armed"] = False
        self.c["mode"] = "Monitor Only"
        self.mem.pop("experiment_until", None)
        await self.save()

    async def tick(self, *_):
        async with self.lock:
            if self.closed:
                return
            now = int(time.time())
            c = self.c
            vals, ages = self.snapshot(now)
            env = {k: v for k, v in vals.items() if k not in c["rooms"] and ":" not in k}
            step = SPEED[c["profile"]]
            slot = now // step * step
            new = slot > self.last_issue
            rooms = {}
            changed = False
            forecast_demand = False
            benefit = False
            for eid, meta in c["rooms"].items():
                v = vals.get(eid)
                cfg = {**c, **meta}
                level = thresholds(cfg)[0]
                latch = self.alerts.setdefault(eid, {})
                msg = alert(latch, v, now, cfg)
                if msg:
                    changed = True
                    if msg != "Recovered" or c.get("recovery_notice"):
                        self.notify(eid, meta["name"] + " • measured " + msg + f" • {v:.2f} pCi/L")
                learned = self.models.get(eid, {})
                d = {k: m for k, m in learned.items() if k != "models"}
                d.update(
                    name=meta["name"],
                    floor=meta["floor"],
                    window=meta["window"],
                    value=v,
                    age=ages.get(eid),
                    level=LEVELS[latch["level"]],
                    severity=latch["level"],
                    live=self.performance.get(eid, {}),
                )
                rooms[eid] = d
                if d.get("drift") and not latch.get("drift"):
                    self.notify(
                        "drift_" + eid,
                        meta["name"] + " • baseline shift. Review changes and relearn.",
                    )
                latch["drift"] = d.get("drift", False)
                if v is None:
                    self.forecasts.pop(eid, None)
                    if not latch.get("missing"):
                        latch["missing"] = True
                        self.notify("missing_" + eid, meta["name"] + " • monitor unavailable")
                    continue
                latch["missing"] = False
                if eid not in self.forecasts or new:
                    try:
                        self.forecasts[eid] = project(
                            self.rows,
                            eid,
                            meta,
                            v,
                            {**vals, **self.weather},
                            learned.get("models", {}),
                            now,
                            level,
                            self.tz,
                            c,
                        )
                    except ValueError, KeyError, TypeError, ArithmeticError:
                        self.forecasts[eid] = project(
                            {}, eid, meta, v, {}, {}, now, level, self.tz, c
                        )
                        self.status = "Model fallback"
                d.update(self.forecasts[eid])
                old = self.rows.get(now // 3600 - 3, {}).get(eid)
                d["rate"] = (
                    round((v - old) / 3, 4) if old is not None and meta["window"] <= 3 else None
                )
                d["rising"] = d["rate"] is not None and d["rate"] > 0.05
                d["unusual"] = (
                    d["rising"] and d.get("baseline") is not None and v - d["baseline"] > 0.5
                )
                d["sustained"] = any(
                    a["value"] is not None and a["value"] >= level
                    for k, a in d.get("averages", {}).items()
                    if k in ("24h", "7d", "30d", "90d", "365d")
                )
                eligible = supported_minutes(d.get("effects", {}), c) is not None
                benefit |= eligible
                d["scenarios"] = {}
                for k, m in d.get("effects", {}).items():
                    if m["evidence"] != "inconclusive" and "3" in d["forecast"]:
                        d["scenarios"][k] = {
                            "reference": d["forecast"]["3"]["value"],
                            "association_adjusted": max(
                                0, round(d["forecast"]["3"]["value"] + m["delta"], 3)
                            ),
                            "association_margin": m["margin"],
                            "n": m["n"],
                        }
                d["advisory"] = any(
                    p.get("reliable") and p.get("probability", 0) >= 0.65 and p["value"] >= level
                    for p in d["forecast"].values()
                )
                if d["advisory"] and not latch.get("advisory"):
                    self.notify(
                        "advisory_" + eid,
                        meta["name"] + " • forecast watch. Check measured conditions.",
                    )
                latch["advisory"] = d["advisory"]
                if d["sustained"] and not latch.get("sustained"):
                    self.notify(
                        "sustained_" + eid, meta["name"] + " • sustained average reached watch"
                    )
                latch["sustained"] = d["sustained"]
                loss = any(
                    x["n"] >= 100 and x["mae"] > x["persistence"] * 1.2 for x in d["live"].values()
                )
                if loss and not latch.get("loss"):
                    self.notify("loss_" + eid, meta["name"] + " • forecast performance declined")
                latch["loss"] = loss
                forecast_demand |= eligible and any(
                    p.get("reliable")
                    and p["value"] >= c["target"] + c["band"]
                    and d["live"].get(h, {}).get("validated")
                    for h, p in d["forecast"].items()
                )
            self.last_issue = slot
            if not self.healthy:
                self.mem["hold"] = "Storage failure"
            if self.mem.get("armed") and now - self.mem.get("last_tick", now) > 120:
                self.mem["hold"] = "Observation interrupted"
            self.mem["last_tick"] = now
            if self.mem.get("armed") and not self.target_valid():
                self.mem["armed"] = False
                self.mem["hold"] = "Switch identity changed"
                self.notify("fault", self.mem["hold"])
            if self.mem.get("experiment_until") and (
                not self.experiment_points or now - self.experiment_points[-1]["t"] >= 60
            ):
                self.experiment_points.append(
                    {
                        "t": now,
                        "rooms": {k: r["value"] for k, r in rooms.items()},
                        "humidity": env.get("humidity"),
                        "airflow": env.get("airflow"),
                        "power": env.get("power"),
                        "temperature": env.get("outside_temperature"),
                    }
                )
            if self.mem.get("experiment_until") and now >= self.mem["experiment_until"]:
                await self.finish_test("Time limit")
            if env.get("outside_temperature") is not None and env.get("temperature") is not None:
                env["temperature_difference"] = round(
                    env["temperature"] - env["outside_temperature"], 3
                )
            plan = control(
                now,
                c,
                self.mem,
                env,
                [d["value"] for d in rooms.values()],
                forecast_demand,
                benefit,
            )
            for key, message in (
                ("blocked", "Ventilation demand is blocked. " + plan["block"]),
                (
                    "ineffective",
                    "Matched ventilation readings were higher. Review equipment and conditions.",
                ),
            ):
                active = (
                    plan["demand"] and not plan["permitted"]
                    if key == "blocked"
                    else any(
                        x["evidence"] == "higher"
                        for r in rooms.values()
                        for x in r.get("effects", {}).values()
                    )
                )
                if c.get("switch") and active and now - self.mem.get("notice_" + key, 0) > 86400:
                    self.notify(key, message)
                    self.mem["notice_" + key] = now
            state = self.hass.states.get(c.get("switch", "switch.none"))
            on = state.state == "on" if state and state.state in ("on", "off") else None
            power = env.get("power")
            action = command(now, c, self.mem, plan, on, power, env.get("airflow"))
            if action:
                await self.drive(action)
            if self.mem.get("experiment_until") and not action and "start" not in self.mem:
                await self.finish_test("Unable to start within limits")
            if self.mem.get("experiment_until") and (
                not plan["permitted"] or self.mem.get("hold") or not self.mem.get("armed")
            ):
                await self.finish_test("Interrupted")
            plan["external_ready"] = (
                bool(c.get("external") and c.get("commissioned"))
                and self.target_valid()
                and on is not None
                and not any(
                    other is not self and other.c.get("switch") == c.get("switch")
                    for other in self.homes.values()
                )
                and plan["request"]
                and not self.mem["armed"]
                and c["mode"] == "Monitor Only"
            )
            plan["effective"] = (
                True
                if any(
                    v["evidence"] == "lower"
                    for r in rooms.values()
                    for v in r.get("effects", {}).values()
                )
                else False
                if any(
                    v["evidence"] == "higher"
                    for r in rooms.values()
                    for v in r.get("effects", {}).values()
                )
                else None
            )
            plan["runtime"] = min(
                (
                    mins
                    for r in rooms.values()
                    if (mins := supported_minutes(r.get("effects", {}), c)) is not None
                ),
                default=None,
            )
            checks = []
            if any(v["value"] is None for v in rooms.values()):
                checks.append("Check missing monitors and last reported times.")
            if not env.get("co2"):
                checks.append("A CO₂ source could help interpret ventilation changes.")
            if self.mem.get("hold"):
                checks.append(self.mem["hold"])
            if c.get("weather") and not self.weather:
                checks.append("No current hourly weather forecast.")
            if (
                "outside_temperature" in env
                and "alternate_temperature" in env
                and abs(env["outside_temperature"] - env["alternate_temperature"]) > 5
            ):
                checks.append(
                    "Outdoor temperature sources differ by more than 5 °C. Review placement."
                )
            self.data = {
                "rooms": rooms,
                "checks": checks,
                "units": c["units"],
                "watts": c["watts"],
                "home": summarize(rooms),
                "floors": {
                    f: summarize({k: r for k, r in rooms.items() if r["floor"] == f})
                    for f in {r["floor"] for r in rooms.values()}
                },
                "environment": env,
                "ventilation": {
                    **plan,
                    "on": on,
                    "mode": c["mode"],
                    "armed": self.mem["armed"],
                    "external": bool(c.get("external") and c.get("commissioned")),
                    "power": power,
                    "running": power >= c["watts"] if power is not None else None,
                    "energy": self.mem.get("energy", {}),
                    "hold": self.mem.get("hold"),
                    "experiment": self.mem.get("experiment_until"),
                },
                "learning": self.status,
                "trained": self.mem.get("trained"),
                "storage": self.storage,
                "backup_gb": self.mem.get("backup_gb"),
                "now": now,
            }
            async_dispatcher_send(self.hass, self.signal)
            if self.healthy and (new or changed or now - self.written >= 60):
                self.written = now
                await self.save()
                if new and now - slot <= 60 and self.mem.get("slot") != slot:
                    self.mem["slot"] = slot
                    await self.worker(self.db.put, "issue", {slot: issued(rooms)})
                    await self.worker(
                        self.db.put,
                        "detail",
                        {
                            slot: {
                                **env,
                                **{k: v for k, v in vals.items() if k.endswith(":occupancy")},
                                **{
                                    k: d["value"]
                                    for k, d in rooms.items()
                                    if d["value"] is not None
                                },
                            }
                        },
                    )
                if not self.loading and self.mem.get("history", now) > now:
                    self.mem["history"] = 0
                if (
                    not self.loading
                    and self.mem.get("history") is not None
                    and now - self.mem.get("history", 0) >= 3600
                ):
                    self.job(self.history(True))
                if c.get("weather") and now - self.mem.get("weather", 0) >= 3600:
                    self.mem["weather"] = now
                    self.job(self.fetch_weather(now))
                from .reports import scheduled

                self.job(scheduled(self, now, changed))

    async def finish_test(self, reason):
        if not self.mem.get("experiment_until"):
            return
        points = self.experiment_points
        valid = [p for p in points if p["power"] is not None]
        changes = {}
        if points:
            for eid, v in points[0]["rooms"].items():
                last = points[-1]["rooms"].get(eid)
                if v is not None and last is not None:
                    changes[self.c["rooms"][eid]["name"]] = round(last - v, 3)
        result = {
            "change_pci_l": changes,
            "samples": len(points),
            "mean_watts": round(mean(p["power"] for p in valid), 2) if valid else None,
            "humidity_before": points[0]["humidity"] if points else None,
            "humidity_after": points[-1]["humidity"] if points else None,
            "reason": reason,
            "type": self.mem.get("experiment"),
            "before": self.mem.get("before"),
            "after": self.data.get("home", {}).get("value"),
            "finding": "Inconclusive • one observation cannot establish an effect",
        }
        self.experiment_points = []
        await self.disarm()
        await self.worker(self.db.put, "result", {int(time.time()): result})
        self.notify("experiment", "Experiment ended • " + reason)
        if "experiment" in self.c.get("reports", ["experiment"]):
            from .reports import report

            self.job(report(self, "experiment"))
