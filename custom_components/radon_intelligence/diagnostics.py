async def async_get_config_entry_diagnostics(hass, entry):
    h = entry.runtime_data
    return {
        "version": entry.version,
        "status": h.status,
        "storage": h.storage,
        "hours": len(h.rows),
        "monitors": [
            {"window": r["window"], "hours": r.get("hours", 0), "reporting": r["value"] is not None}
            for r in h.data["rooms"].values()
        ],
        "control_armed": h.mem["armed"],
        "external_enabled": bool(h.c.get("consent")),
    }
