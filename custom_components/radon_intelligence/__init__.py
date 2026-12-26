"""Radon Intelligence. Local observations start before any learning job."""

from pathlib import Path

import probatio as vol
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import intent
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers.service import async_register_admin_service

from .api import execute
from .archive import Archive
from .coordinator import Home
from .reports import answer
from .rules import DOMAIN

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON)
URL = "/radon-assets/radon.js?v=0.1.0"


class Summary(intent.IntentHandler):
    intent_type = "RadonIntelligenceSummary"

    async def async_handle(self, intent_obj):
        response = intent_obj.create_response()
        response.async_set_speech(
            " ".join(answer(h, "summary") for h in intent_obj.hass.data[DOMAIN].values())
            or "Radon monitoring is unavailable."
        )
        return response


async def async_setup(hass, config):
    hass.data[DOMAIN] = {}
    await hass.http.async_register_static_paths(
        [StaticPathConfig("/radon-assets", str(Path(__file__).parent / "www"), False)]
    )
    frontend.add_extra_js_url(hass, URL)
    intent.async_register(hass, Summary())

    async def manage(call):
        homes = hass.data[DOMAIN]
        if call.data["operation"] == "homes":
            return {"homes": {k: h.entry.title for k, h in homes.items()}}
        home = (
            homes.get(call.data.get("entry_id"))
            if "entry_id" in call.data or len(homes) != 1
            else next(iter(homes.values()))
        )
        if not home or home.closed:
            raise HomeAssistantError("Select an active home")
        # Stop can never queue behind AI, reports or a long data export.
        if call.data["operation"] == "stop":
            return await execute(home, "stop", {}, call.context.user_id)
        async with home.api_lock:
            return await execute(
                home, call.data["operation"], call.data.get("parameters", {}), call.context.user_id
            )

    async_register_admin_service(
        hass,
        DOMAIN,
        "manage",
        manage,
        vol.Schema(
            {
                vol.Required("operation"): str,
                vol.Optional("entry_id"): str,
                vol.Optional("parameters"): dict,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def reload_entry(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass, entry):
    homes = hass.data[DOMAIN]
    if not homes:
        await panel_custom.async_register_panel(
            hass,
            "radon-intelligence",
            "radon-intelligence-panel",
            "Radon Intelligence",
            "mdi:chart-bell-curve",
            module_url=URL,
            require_admin=True,
        )
    home = entry.runtime_data = Home(hass, entry)
    homes[entry.entry_id] = home
    cap = min(h.c.get("budget", 100) for h in homes.values())
    for h in homes.values():
        h.db.budget = int(cap * 1e6)
    try:
        await home.start()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        homes.pop(entry.entry_id, None)
        if not homes:
            frontend.async_remove_panel(hass, "radon-intelligence")
        raise
    labels = lr.async_get(hass)
    label = labels.async_get_label_by_name("Radon Intelligence") or labels.async_create(
        "Radon Intelligence", icon="mdi:chart-bell-curve"
    )
    entities = er.async_get(hass)
    devices = dr.async_get(hass)
    for e in er.async_entries_for_config_entry(entities, entry.entry_id):
        if label.label_id not in e.labels:
            entities.async_update_entity(e.entity_id, labels=e.labels | {label.label_id})
        if (
            e.device_id
            and (device := devices.async_get(e.device_id))
            and label.label_id not in device.labels
        ):
            devices.async_update_device(device.id, labels=device.labels | {label.label_id})
    entry.async_on_unload(entry.add_update_listener(reload_entry))


async def async_unload_entry(hass, entry):
    home = entry.runtime_data
    await home.shutdown()
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    homes = hass.data[DOMAIN]
    homes.pop(entry.entry_id, None)
    if not homes:
        frontend.async_remove_panel(hass, "radon-intelligence")
    return True


async def async_remove_entry(hass, entry):
    await hass.async_add_executor_job(Archive(hass.config.path(DOMAIN), entry.entry_id).remove)
