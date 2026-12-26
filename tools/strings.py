import json
from pathlib import Path

from custom_components.radon_intelligence.config_flow import pages

root = Path("custom_components/radon_intelligence")
notes = {
    "user": "Local analysis and measured monitoring. Advanced setup adds equipment limits and report schedules. All homes start in Monitor Only.",
    "monitors": "Select one active source for each physical monitor. Avoid peaks and duplicate summaries.",
    "rooms": "{summary}. Verify this room. Window in hours, 0 for instantaneous, 1 for a one-hour moving average, 24 for a one-day source. Optional inputs map roles to entity IDs. Display units are shared by this home.",
    "environment": "Check suggestions. Only choose relevant instruments. Use floor and room overrides for shared inputs. Leave optional sources empty when absent.",
    "alerts": "Watch / Elevated in pCi/L with hours of persistence. More sensitive 1.5 for 2h / 2 for 1h. Standard 2 for 3h / 3 for 2h. Less sensitive 3 for 6h / 3.5 for 3h. All three use immediate High at 4. Recovery defaults to 0.2 below for 60 min. Custom opens an editor. These are monitoring preferences.",
    "learning": "Balanced refreshes every 15 min, Lightweight every 30 and Advanced every 10. All uses available hourly history subject to retention and storage limits.",
    "ventilation": "Only select a discretionary ventilator. Control is disabled. Existing owners must release equipment before native control. Demand thresholds are independent of measured alerts.",
    "protection": "Active or unknown interlocks inhibit requests. Connect conflict to an independent signal that is on when the original controller owns the switch. Temperature limits use °C.",
    "equipment": "Example limits only. Verify against your installation. Commissioning requires switch, power, conflict, fireplace, AQI, indoor and outdoor temperature and humidity, rain or weather, and airflow for blower control. Arming is separate.",
    "occupancy": "Optional schedules use the Home Assistant time zone. An occupancy input takes precedence.",
    "privacy": "No external processing by default. A cloud AI task can send selected aggregates outside your home. Use a dedicated task with no tool access.",
    "consent": "{summary} Consent is reset when editing the options.",
    "review": "{summary}. Verify these settings before saving. You can edit them later using Configure.",
}
steps = {
    k: {
        "title": k.title(),
        "description": notes.get(k, "Adjust the settings for this home."),
        "data": {key: s[2] for key, s in fields.items()},
    }
    for k, fields in pages({}).items()
}
part = {
    "step": steps,
    "error": {
        "invalid": "Check required sources, distinct devices, names, units, threshold ordering, mapping keys and limits."
    },
}
options = {**part, "step": {("init" if k == "user" else k): v for k, v in steps.items()}}
for f in ("strings.json", "translations/en.json"):
    (root / f).write_text(
        json.dumps(
            {"title": "Radon Intelligence", "config": part, "options": options},
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
