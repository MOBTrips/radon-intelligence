"""A wizard shared by config and options. No switch can be armed here."""

import re
from copy import deepcopy

import probatio as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import selector as sel

from .rules import DOMAIN, GUARDS, PROFILES, ROLES, SPEED, normalize, number, thresholds


def choose(values, multi=False):
    return sel.SelectSelector({"options": list(values), "multiple": multi, "mode": "dropdown"})


def entity(domain, multi=False):
    return sel.EntitySelector({"domain": domain, "multiple": multi})


def num(a, b):
    return sel.NumberSelector({"min": a, "max": b, "step": "any", "mode": "box"})


def obj():
    return sel.ObjectSelector()


def switch():
    return sel.BooleanSelector()


def text():
    return sel.TextSelector()


def mapping(hass, eid):
    s = hass.states.get(eid)
    e = er.async_get(hass).async_get(eid)
    dev = dr.async_get(hass).async_get(e.device_id) if e and e.device_id else None
    area_id = e and (e.area_id or (dev and dev.area_id))
    area = ar.async_get(hass).async_get_area(area_id) if area_id else None
    floor = fr.async_get(hass).async_get_floor(area.floor_id) if area and area.floor_id else None
    label = area.name if area else s.name if s else eid
    w = (
        24
        if re.search("1_day|24h|daily", eid)
        else 1
        if dev and "RD200" in (dev.model or "").upper()
        else 0
    )
    return {
        "name": label,
        "floor": floor.name if floor else "Unassigned",
        "window": w,
        "area": area_id or "",
        "device": dev.id if dev else eid,
    }


def discover(hass):
    found = {}
    options = {}
    for s in hass.states.async_all("sensor"):
        eid = s.entity_id
        e = er.async_get(hass).async_get(eid)
        if e and (e.disabled or e.platform == DOMAIN) or number(s.state) is None:
            continue
        u = s.attributes.get("unit_of_measurement", "")
        if normalize("radon", s.state, u) is not None:
            if re.search("peak|month|longterm|maximum|7_day|30_day|weekly", eid):
                continue
            d = mapping(hass, eid)
            weight = 2 if d["window"] == 24 else 3 if "average" in eid else 1
            if d["device"] not in found or weight < found[d["device"]][0]:
                found[d["device"]] = (weight, eid)
            continue
        for key, regex in (
            ("co2", "carbon_dioxide|co2$"),
            ("humidity", "_humidity$"),
            ("temperature", "_temperature$"),
            ("airflow", "_airflow$"),
            ("rpm", "blower_speed"),
            ("wind", "wind_speed"),
            ("dew_point", "dew_point"),
            ("aqi", "air_quality_index"),
            ("pressure", "atmospheric_pressure"),
            ("barometer", "_pressure$"),
            ("outside_temperature", "(outside|outdoor).*temperature"),
            ("outside_humidity", "relative_humidity"),
        ):
            if re.search(regex, eid) and normalize(key, s.state, u) is not None:
                options.setdefault(key, []).append(eid)
    suggestions = {k: v[0] for k, v in options.items() if len(v) == 1}
    return [eid for _, eid in found.values()], suggestions


def validate(c):
    if not c["monitors"] or len(set(c["monitors"])) != len(c["monitors"]):
        raise ValueError
    t = thresholds(c)
    if not all(number(v) is not None for v in t) or not (0 < t[0] < t[2] < t[4] <= 4):
        raise ValueError
    if c.get("band", 0.15) >= c.get("target", 1.65):
        raise ValueError
    for k in ("extra", "retention", "rooms"):
        if not isinstance(c.get(k, {}), dict):
            raise ValueError

    def roles(items):
        if not isinstance(items, dict):
            raise ValueError
        for k, v in items.items():
            if (
                k not in ROLES
                or not isinstance(v, str)
                or not re.fullmatch(
                    r"(sensor|binary_sensor|input_boolean|person|device_tracker|fan|switch|climate)\.[a-z0-9_]+",
                    v,
                )
            ):
                raise ValueError

    roles(c.get("extra", {}))
    if any(k in c and c[k] != v for k, v in c.get("extra", {}).items()):
        raise ValueError
    if not isinstance(c.get("floor_inputs", {}), dict):
        raise ValueError
    for vals in c.get("floor_inputs", {}).values():
        roles(vals)
    for r in c.get("rooms", {}).values():
        if (
            not isinstance(r, dict)
            or not isinstance(r.get("name"), str)
            or not r["name"].strip()
            or not isinstance(r.get("floor"), str)
            or type(r.get("window")) not in (float, int)
            or not 0 <= r["window"] <= 24
        ):
            raise ValueError
        if set(r) - {"name", "floor", "window", "inputs", "sensitivity"}:
            raise ValueError
        roles(r.get("inputs", {}))
        if "sensitivity" in r and r["sensitivity"] not in PROFILES:
            raise ValueError
        if c.get("margin", 0.2) >= thresholds({**c, **r})[0]:
            raise ValueError
    for k, v in c.get("retention", {}).items():
        if (
            k not in ("hour", "issue", "weather", "usage", "detail", "run", "report")
            or type(v) is not int
            or not 1 <= v <= 36500
        ):
            raise ValueError
    if c.get("margin", 0.2) >= t[0] or c.get("aqi_margin", 5) > c.get("aqi_limit", 50):
        raise ValueError
    if c.get("external") and not c.get("commissioned"):
        raise ValueError
    if c.get("commissioned"):
        required = (
            "switch",
            "power",
            "aqi",
            "conflict",
            "fireplace",
            "outside_temperature",
            "outside_humidity",
            "temperature",
            "humidity",
        )
        if not all(c.get(k) for k in required) or not (c.get("rain") or c.get("weather")):
            raise ValueError
        if c.get("require_blower") and not c.get("airflow"):
            raise ValueError
        if (
            c["min_on"] > c["max_on"]
            or c["daily"] < c["max_on"]
            or c["grace"] >= c["max_on"] * 60
            or c["cold"] >= c["hot"]
        ):
            raise ValueError
        if not c.get("moisture") or not c.get("rain_block"):
            raise ValueError
        if re.search(r"mitigation|sub_?slab|radon_?fan", c["switch"]):
            raise ValueError
    if c.get("consent") and not c.get("provider"):
        raise ValueError
    if set(c.get("extra", {})).intersection(set(c.keys()) - set(ROLES)):
        raise ValueError
    if "priority" in c and (
        not isinstance(c["priority"], list) or any(not isinstance(x, str) for x in c["priority"])
    ):
        raise ValueError


LABELS = {}


def pages(c):
    # selector, initial value, label. None = optional.
    return {
        "user": {
            "name": (text(), "Home", "Home name"),
            "advanced": (switch(), False, "Configure equipment safeguards and reporting"),
        },
        "monitors": {
            "monitors": (entity("sensor", True), [], "One concentration source per device")
        },
        "rooms": {
            "name": (text(), "Room", "Room name"),
            "floor": (text(), "Unassigned", "Floor"),
            "window": (num(0, 24), 0, "Device averaging window in hours"),
            "inputs": (obj(), {}, "Optional room input mapping"),
            "sensitivity": (choose(["Inherit", *PROFILES]), "Inherit", "Room sensitivity"),
            "units": (choose(["Auto", "pCi/L", "Bq/m³"]), "Auto", "Display units"),
        },
        "environment": {
            **{
                k: (entity("sensor"), None, k.replace("_", " ").title())
                for k in "co2 humidity temperature pressure outside_temperature outside_humidity wind dew_point barometer airflow rpm aqi".split()
            },
            "weather": (entity("weather"), None, "Hourly weather provider"),
            "extra": (obj(), {}, "Additional shared inputs"),
            "floor_inputs": (obj(), {}, "Inputs by floor name"),
        },
        "alerts": {
            "sensitivity": (choose([*PROFILES, "Custom"]), "Standard", "Alert profile"),
            "margin": (num(0, 2), 0.2, "Recovery margin (pCi/L)"),
            "recovery_min": (num(1, 1440), 60, "Recovery minutes"),
            "notifications": (switch(), False, "Persistent notifications"),
            "recovery_notice": (switch(), False, "Notify on recovery"),
        },
        "custom": {
            k: (num(0, 48), d, label)
            for k, d, label in zip(
                ["watch", "watch_h", "elevated", "elevated_h", "high"],
                PROFILES["Standard"],
                [
                    "Watch pCi/L",
                    "Watch hours",
                    "Elevated pCi/L",
                    "Elevated hours",
                    "High pCi/L (maximum 4)",
                ],
            )
        },
        "learning": {
            "profile": (choose(SPEED), "Balanced", "Performance"),
            "lookback": (
                choose(["All", "12 months", "6 months", "Installation"]),
                "All",
                "Initial history",
            ),
            "retention": (obj(), {}, "Override retention (days)"),
            "stale": (num(15, 1440), 150, "Maximum source age (minutes)"),
            "budget": (num(10, 100), 100, "Shared storage budget (MB)"),
        },
        "ventilation": {
            "switch": (entity("switch"), None, "Ventilation switch only • never a mitigation fan"),
            "power": (entity("sensor"), None, "Ventilator power"),
            "target": (num(0.2, 4), 1.65, "Demand target (pCi/L)"),
            "band": (num(0, 1), 0.15, "Demand hysteresis (pCi/L)"),
            "price": (num(0, 100), 0, "Cost per kWh (0 disables)"),
            "watts": (num(0.1, 10000), 10, "Running threshold (W)"),
        },
        "protection": {
            **{
                k: (
                    entity(
                        ["binary_sensor", "input_boolean", "schedule"]
                        + (["automation"] if k == "conflict" else [])
                    ),
                    None,
                    k.title() + " input",
                )
                for k in [*GUARDS, "minimum", "prepare"]
            },
            **{
                k: (entity("sensor"), None, k.upper() + " reading")
                for k in ("pm25", "pm10", "ozone", "pollen")
            },
            **{
                k + "_limit": (num(0, 2000), d, k.upper() + " cutoff in configured units")
                for k, d in (("pm25", 12), ("pm10", 54), ("ozone", 50), ("pollen", 5))
            },
            "rain": (entity(["sensor", "binary_sensor"]), None, "Precipitation"),
            "require_blower": (switch(), True, "Require HVAC airflow"),
            "moisture": (switch(), True, "Moisture protection"),
            "rain_block": (switch(), True, "Rain protection"),
            "drying": (switch(), False, "Allow drying demand"),
            "favorable": (switch(), False, "Request favorable outdoor air"),
            "priority": (
                obj(),
                [
                    "Manual",
                    "Minimum schedule",
                    "Measured radon",
                    "CO₂",
                    "Forecast",
                    "Before occupancy",
                    "Drying",
                    "Favorable weather",
                    "Experiment",
                ],
                "Demand display priority",
            ),
            **{
                k: (num(a, b), d, label)
                for k, a, b, d, label in [
                    ("aqi_limit", 1, 500, 50, "AQI cutoff"),
                    ("aqi_margin", 0, 50, 5, "AQI recovery margin"),
                    ("co2_limit", 400, 3000, 650, "CO₂ target (ppm)"),
                    ("humidity_limit", 20, 100, 60, "Indoor humidity (%)"),
                    ("gain", 0, 10, 1.5, "Maximum moisture gain (g/m³)"),
                    ("dew_max", -30, 40, 12.8, "Outdoor dew point limit (°C)"),
                    ("cold", -50, 20, 0, "Cold restriction (°C)"),
                    ("hot", 15, 60, 35, "Hot restriction (°C)"),
                ]
            },
        },
        "equipment": {
            **{
                k: (num(a, b), d, label)
                for k, a, b, d, label in [
                    ("min_on", 1, 120, 15, "Minimum on (minutes)"),
                    ("min_off", 1, 180, 15, "Minimum off (minutes)"),
                    ("max_on", 1, 720, 60, "Maximum run (minutes)"),
                    ("daily", 1, 1440, 240, "Daily limit (minutes)"),
                    ("starts_hour", 1, 12, 2, "Starts per hour"),
                    ("grace", 30, 600, 120, "Feedback deadline (seconds)"),
                    ("min_cfm", 1, 5000, 100, "Minimum HVAC airflow (CFM)"),
                ]
            },
            "external": (
                switch(),
                False,
                "Delegate control to an external automation and disable native starts",
            ),
            "commissioned": (
                switch(),
                False,
                "I verified the equipment, physical interlocks, limits, balance and combustion safety. This switch controls only discretionary ventilation.",
            ),
        },
        "occupancy": {
            "occupancy": (
                entity(["binary_sensor", "input_boolean", "schedule"]),
                None,
                "Shared occupancy",
            ),
            "sleep": (switch(), False, "Estimate sleeping-period concentrations"),
            "bed": (num(0, 23), 21, "Start hour (local)"),
            "wake": (num(0, 23), 7, "End hour (local)"),
        },
        "reports": {
            "reports": (
                choose(
                    ["morning", "evening", "daily", "weekly", "monthly", "event", "experiment"],
                    True,
                ),
                ["weekly", "monthly", "event", "experiment"],
                "Local reports",
            ),
            "morning": (num(0, 23), 7, "Morning report hour"),
            "evening": (num(0, 23), 19, "Evening report hour"),
            **{
                f"repeat_{i}": (num(1, 168), d, "Repeat " + k + " (h)")
                for i, (k, d) in enumerate(zip(["watch", "elevated", "high"], [24, 12, 6]), 1)
            },
        },
        "privacy": {
            "provider": (entity("ai_task"), None, "Text-only AI task with tools disabled"),
            "share": (
                choose(["measurements", "forecasts", "environment", "equipment"], True),
                ["measurements", "forecasts"],
                "Allowed aggregate categories",
            ),
            "auto_ai": (switch(), False, "Enhance scheduled reports"),
            "cap": (num(1, 100), 10, "Daily request cap"),
        },
        "consent": {
            "consent": (switch(), False, "Allow these summaries to be sent to this provider")
        },
        "review": {},
    }


STEPS = list(pages({}))


class Wizard:
    def show(self, step, error=None):
        c = self.settings
        preview = ""
        if step == "rooms":
            eid = c["monitors"][self.room_index]
            preview = f"{self.room_index + 1} / {len(c['monitors'])} · {eid}"
            room = c.get("rooms", {}).get(eid, mapping(self.hass, eid))
        if step == "consent":
            preview = f"{c.get('provider')} · {', '.join(c.get('share', []))}. Preview actual values in the panel before sending. No room names, identifiers or schedules."
        if step == "review":
            preview = f"{c['name']} · {len(c['monitors'])} monitors · {c['sensitivity']} · {c['profile']} · {c['lookback']} · Monitor Only · AI {'allowed' if c.get('consent') else 'disabled'}"
        schema = {}
        for k, (field, default, _) in pages(c)[step].items():
            v = (room if step == "rooms" and k != "units" else c).get(k, default)
            marker = (
                vol.Optional(k, description={"suggested_value": v} if v is not None else {})
                if default is None
                else vol.Required(k, default=v)
            )
            schema[marker] = field
        self.current = step
        return self.async_show_form(
            step_id=step if not self.editing or step != "user" else "init",
            data_schema=vol.Schema(schema),
            errors={"base": error} if error else {},
            description_placeholders={"summary": preview},
            last_step=step == "review",
        )

    async def advance(self, step, data):
        if data is None:
            return self.show(step)
        c = self.settings
        old = deepcopy(c)
        if step == "rooms":
            row = dict(data)
            c["units"] = row.pop("units")
            if row["sensitivity"] == "Inherit":
                row.pop("sensitivity")
            c.setdefault("rooms", {})[c["monitors"][self.room_index]] = row
            try:
                validate(c)
            except KeyError, ValueError, TypeError, AttributeError:
                self.settings = old
                return self.show(step, "invalid")
            self.room_index += 1
            if self.room_index < len(c["monitors"]):
                return self.show("rooms")
            return self.show("environment")
        for k in pages(c)[step]:
            c.pop(k, None)
        c.update(data)
        try:
            if step == "user":
                if not c["name"].strip() or any(
                    e.title.casefold() == c["name"].strip().casefold()
                    and e.entry_id != self.editing
                    for e in self.hass.config_entries.async_entries(DOMAIN)
                ):
                    raise ValueError
            if step == "monitors":
                if len({mapping(self.hass, e)["device"] for e in c["monitors"]}) != len(
                    c["monitors"]
                ):
                    raise ValueError
                for eid in c["monitors"]:
                    s = self.hass.states.get(eid)
                    ent = er.async_get(self.hass).async_get(eid)
                    if (
                        ent
                        and ent.platform == DOMAIN
                        or not s
                        or normalize("radon", 1, s.attributes.get("unit_of_measurement")) is None
                        or re.search("peak|longterm", eid)
                    ):
                        raise ValueError
                self.room_index = 0
                c["rooms"] = {k: r for k, r in c.get("rooms", {}).items() if k in c["monitors"]}
            if step == "privacy":
                c["consent"] = False
            if step == "ventilation" and not c["advanced"]:
                c["commissioned"] = False
            if step == "equipment" and c.get("commissioned"):
                target = self.hass.states.get(c["switch"])
                row = er.async_get(self.hass).async_get(c["switch"])
                if (
                    not row
                    or not target
                    or re.search(r"mitigation|sub[ -]?slab|radon", target.name, re.I)
                ):
                    raise ValueError
                c["target_registry_id"] = row.id
            elif step == "equipment":
                c.pop("target_registry_id", None)
            if (
                step not in ("user", "alerts", "protection")
                or step == "alerts"
                and c["sensitivity"] != "Custom"
            ):
                validate(c)
        except KeyError, ValueError, TypeError, AttributeError:
            self.settings = old
            return self.show(step, "invalid")
        if step == "review":
            if self.editing:
                if self.config_entry.title != c["name"]:
                    self.hass.config_entries.async_update_entry(self.config_entry, title=c["name"])
                return self.async_create_entry(title="", data=c)
            return self.async_create_entry(title=c["name"].strip(), data=c)
        following = [
            s
            for s in STEPS[STEPS.index(step) + 1 :]
            if (s != "custom" or c.get("sensitivity") == "Custom")
            and (s not in ("protection", "equipment", "reports") or c.get("advanced"))
            and (s != "consent" or c.get("provider"))
        ]
        return self.show(following[0])


def handler(step):
    async def handle(self, user_input=None):
        return await self.advance(step, user_input)

    return handle


for _step in STEPS[1:]:
    setattr(Wizard, "async_step_" + _step, handler(_step))


class Flow(Wizard, config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    editing = None

    async def async_step_user(self, user_input=None):
        if user_input is None:
            sensors, hints = discover(self.hass)
            self.settings = {"monitors": sensors, **hints}
        return await self.advance("user", user_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()


class Options(Wizard, config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is None:
            self.editing = self.config_entry.entry_id
            self.settings = deepcopy(dict(self.config_entry.options or self.config_entry.data))
            self.settings["commissioned"] = False
            self.settings["external"] = False
        return await self.advance("user", user_input)
