"""Sparse native state. Large analytics remain in the administrative API."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.button import ButtonEntity
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo, Entity, EntityCategory

from .api import execute
from .rules import DOMAIN, HORIZONS, WINDOWS


def read(d, path):
    for key in path:
        if not isinstance(d, dict):
            return None
        d = d.get(key)
    return d


class Base(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, h, group, title, label, path, unit=None, optional=False):
        self.h = h
        self.path = path
        self.unit = unit
        self._attr_name = label
        self._attr_entity_registry_enabled_default = not optional
        if optional:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, h.id + "_" + group)},
            name=h.entry.title + " " + title,
            manufacturer="Radon Intelligence",
            model="Local analysis",
            sw_version="0.1.0",
        )
        self._attr_unique_id = h.id + "_" + group + "_" + label.lower().replace(" ", "_")
        self._attr_icon = "mdi:chart-bell-curve"
        self._prev = object()

    async def async_added_to_hass(self):
        self.async_on_remove(async_dispatcher_connect(self.h.hass, self.h.signal, self.refresh))

    @callback
    def refresh(self):
        v = read(self.h.data, self.path)
        if v != self._prev:
            self._prev = v
            self.async_write_ha_state()


class Reading(Base, SensorEntity):
    @property
    def native_value(self):
        v = read(self.h.data, self.path)
        if isinstance(v, str):
            return v[:250]
        if v is not None and self.unit == "Bq/m³":
            return round(v * 37, 2)
        return round(v, 3) if isinstance(v, float) else v

    @property
    def native_unit_of_measurement(self):
        return self.unit

    @property
    def state_class(self):
        if (
            self.unit in ("pCi/L", "Bq/m³")
            and "forecast" not in self.path
            and not self._attr_name.startswith("Peak")
        ):
            return SensorStateClass.MEASUREMENT
        return None


class Flag(Base, BinarySensorEntity):
    @property
    def is_on(self):
        v = read(self.h.data, self.path)
        return bool(v) if v is not None else None


class Action(Base, ButtonEntity):
    async def async_press(self):
        await execute(self.h, self.path[0], {}, None)


def generate(h, platform):
    unit = h.c["units"]
    if unit == "Auto":
        st = h.hass.states.get(h.c["monitors"][0])
        unit = (
            "Bq/m³"
            if st and str(st.attributes.get("unit_of_measurement")).lower().startswith("bq")
            else "pCi/L"
        )
    data = h.data
    if platform == "button":
        return [
            Action(h, "home", "Intelligence", label, [op])
            for label, op in [
                ("Relearn", "relearn"),
                ("Disarm and stop experiment", "stop"),
                ("Generate report", "report"),
            ]
        ]
    all_entities = []

    def add(group, title, path, label, u=None, optional=False, flag=False):
        if flag != (platform == "binary_sensor"):
            return
        all_entities.append((Flag if flag else Reading)(h, group, title, label, path, u, optional))

    for e, meta in h.c["rooms"].items():
        reg = er.async_get(h.hass).async_get(e)
        group = reg.id if reg else e

        def room(path, *args, **kw):
            add(group, meta["name"], ["rooms", e, *path], *args, **kw)

        room(["level"], "Measured status")
        room(["age"], "Source age", "s", True)
        room(["hours"], "Historical hours", "h", True)
        room(["occupied"], "Occupied mean", unit, not h.c.get("sleep") and "occupancy" not in h.c)
        room(["rate"], "Recent change", "pCi/L/h", True)
        for k in [*WINDOWS, "since_install"]:
            if WINDOWS.get(k, 999) < meta["window"]:
                continue
            room(
                ["averages", k, "value"],
                k.replace("_", " ").capitalize() + " mean",
                unit,
                k not in ("24h", "7d", "30d", "90d"),
            )
            room(
                ["averages", k, "coverage"],
                k.replace("_", " ").capitalize() + " coverage",
                None,
                True,
            )
        for hr in HORIZONS:
            room(["forecast", str(hr), "value"], f"Forecast {hr}h", unit)
            room(["forecast", str(hr), "mae"], f"Historical error {hr}h", unit, True)
            room(["live", str(hr), "mae"], f"Live error {hr}h", unit, True)
        for k, label in [
            ("severity", "Measured alert"),
            ("advisory", "Forecast advisory"),
            ("sustained", "Sustained watch"),
            ("rising", "Rising"),
            ("drift", "Baseline shift"),
            ("unusual", "Unusual rise"),
        ]:
            room([k], label, flag=True)
    for f in [None, *data["floors"]]:
        p = ["floors", f] if f else ["home"]
        for k, label, u in [
            ("value", "Highest reading", unit),
            ("peak", "Peak forecast", unit),
            ("count", "Reporting monitors", None),
            ("highest", "Highest room", None),
            ("shared_rise", "Shared rise", None),
        ]:
            add(
                "floor_" + f if f else "home",
                f or "Intelligence",
                [*p, k],
                label,
                u,
                flag=k == "shared_rise",
            )
    add("home", "Intelligence", ["learning"], "Learning")
    add("home", "Intelligence", ["storage", "bytes"], "Database size", "B", True)
    add("home", "Intelligence", ["storage", "warning"], "Storage warning", flag=True)
    add("home", "Intelligence", ["backup_gb"], "Last backup", "GB", True)
    for k, label in [
        ("mode", "Mode"),
        ("reason", "Reason"),
        ("block", "Block reason"),
        ("hold", "Override"),
        ("demand", "Ventilation requested"),
        ("permitted", "Ventilation permitted"),
        ("external_ready", "Ready to ventilate"),
        ("effective", "Evidence of lower readings"),
        ("measured", "Measured demand"),
        ("forecast", "Forecast demand"),
        ("running", "Power detected"),
        ("armed", "Controller armed"),
        ("experiment", "Experiment active"),
    ]:
        add(
            "vent",
            "Ventilation",
            ["ventilation", k],
            label,
            flag=k not in ("mode", "reason", "block", "hold"),
        )
    add("vent", "Ventilation", ["ventilation", "runtime"], "Suggested duration", "min")
    return all_entities
