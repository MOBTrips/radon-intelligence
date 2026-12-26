"""Reports remain useful without a provider. Only selected aggregates leave this module."""

import asyncio
import hashlib
import json
import time
from datetime import datetime
from statistics import mean


def payload(home):
    c = home.c
    d = home.data
    fields = {}
    for k in c.get("share", []):
        if k == "measurements":
            fields[k] = {"highest_pci_l": d["home"]["value"], "reporting": d["home"]["count"]}
        if k == "forecast" or k == "forecasts":
            fields[k] = {"highest_predicted_pci_l": d["home"]["peak"]}
        if k == "environment":
            fields[k] = {
                r: v
                for r, v in d["environment"].items()
                if r in ("wind", "co2", "humidity", "outside_temperature", "outside_humidity")
            }
        if k == "equipment":
            fields[k] = {
                "power_w": d["ventilation"]["power"],
                "energy_kwh": d["ventilation"]["energy"].get("kwh"),
            }
    return fields


def answer(home, question):
    q = question.lower()
    d = home.data
    vent = d["ventilation"]
    rlist = list(d["rooms"].values())
    matches = [r for r in rlist if r["name"].casefold() in q.casefold()]
    parts = []
    if any(
        k in q
        for k in (
            "erv",
            "ventilat",
            "moisture",
            "weather",
            "rain",
            "air ",
            "humid",
            "report",
            "summary",
        )
    ):
        parts.append(
            f"{vent['mode']}. Demand: {vent['reason']}. Restriction: {vent['block'] or 'none reported'}."
        )
        if vent.get("outdoor_ah") is not None and vent.get("indoor_ah") is not None:
            parts.append(
                f"Outdoor moisture {vent['outdoor_ah']} versus indoor {vent['indoor_ah']} g/m³."
            )
        energy = vent.get("energy", {})
        if energy.get("kwh") is not None:
            parts.append(
                f"{energy['kwh']} kWh over {energy['observed_hours']} recorded hours in the last 30 days."
            )
    for r in matches or rlist:
        label = r["name"]
        if r["value"] is None:
            parts.append(label + " has no fresh measurement.")
            continue
        parts.append(f"{label} {r['value']:.2f} pCi/L ({r['level']}).")
        if "why" in q or "factor" in q or "condition" in q:
            factors = r.get("factors", [])[:3]
            parts.append(
                "Historical associations, not causes: "
                + ", ".join(f"{f['factor']} r={f['r']:+.2f}" for f in factors)
                if factors
                else "Insufficient historical comparisons."
            )
        if "accur" in q or "error" in q:
            parts.append(
                "Live mean absolute errors: "
                + (
                    ", ".join(
                        f"{h} h {m['mae']:.2f} pCi/L ({m['n']} scores)"
                        for h, m in r.get("live", {}).items()
                    )
                    or "awaiting outcomes"
                )
            )
        if any(
            s in q
            for s in (
                "forecast",
                "peak",
                "tonight",
                "tomorrow",
                "evening",
                "report",
                "summary",
                "expect",
            )
        ):
            when = datetime.fromtimestamp(r["peak_time"], home.tz).strftime("%a %H:%M")
            parts.append(f"Highest sampled forecast {r['peak']:.2f} pCi/L at {when}.")
        if "effect" in q or "erv" in q:
            parts.append(
                "Matched observations: "
                + (
                    ", ".join(
                        f"{k} h {m['evidence']} ({m['n']} pairs)"
                        for k, m in r.get("effects", {}).items()
                    )
                    or "insufficient evidence"
                )
            )
        if "sleep" in q or "overnight" in q or "morning" in q:
            parts.append(
                f"Occupied-period mean {r['occupied']:.2f} pCi/L over {r['occupied_hours']} recorded hours."
                if r.get("occupied") is not None
                else "Occupancy coverage unavailable."
            )
    return " ".join(parts)


async def enhance(home, kind, expected=None):
    """Provider may order a short set of known claims. No free-form clinical advice."""
    c = home.c
    facts = payload(home)
    if (
        not c.get("consent")
        or not c.get("provider")
        or not facts
        or not home.healthy
        or (expected is not None and expected != facts)
    ):
        return ""
    choices = {}
    if "measurements" in facts:
        choices["measurements"] = "Check individual room trends and measurement coverage."
    if "forecasts" in facts:
        choices["forecasts"] = (
            "Compare forecasts against subsequent measurements and the baseline error."
        )
    if "equipment" in facts:
        choices["equipment"] = "Power consumption alone cannot establish outdoor airflow."
    if "environment" in facts:
        choices["environment"] = "Review outdoor moisture alongside recent indoor humidity."
    message = json.dumps({"facts": facts, "permitted_topics": list(choices)}, sort_keys=True)
    key = hashlib.sha256((c["provider"] + message).encode()).hexdigest()
    async with home.ai_lock:
        now = int(time.time())
        if key in home.cached and now - home.cached[key][0] < 3600:
            return home.cached[key][1]
        usage = await home.worker(home.db.get, "usage", now - 86400)
        if (
            len(usage) >= c.get("cap", 10)
            or not c.get("consent")
            or key in home.sent
            and now - home.sent[key] < 300
        ):
            return ""
        home.sent[key] = now
        stamp = max(now, max(usage, default=0) + 1)
        await home.worker(
            home.db.put, "usage", {stamp: {"provider": c["provider"], "purpose": kind}}
        )
        if (
            not await home.worker(home.db.get, "usage", stamp, stamp + 1)
            or not c.get("consent")
            or getattr(home, "closed", False)
        ):
            return ""
        try:
            async with asyncio.timeout(25):
                result = await home.hass.services.async_call(
                    "ai_task",
                    "generate_data",
                    {
                        "entity_id": c["provider"],
                        "task_name": "Radon intelligence",
                        "instructions": "Choose one or two relevant topics to explain these aggregates. Return only a JSON list of permitted topic IDs. No tools. "
                        + message,
                    },
                    blocking=True,
                    return_response=True,
                )
            ids = json.loads(result["data"])
            if not isinstance(ids, list) or not c.get("consent"):
                return ""
            text = " ".join(choices[i] for i in ids[:2] if isinstance(i, str) and i in choices)
            home.cached = {k: v for k, v in home.cached.items() if now - v[0] < 3600}
            home.cached[key] = (now, text)
            return text
        except Exception:
            return ""


async def report(home, kind, external=False):
    questions = {
        "weekly": "accuracy effects",
        "monthly": "accuracy conditions",
        "daily": "conditions",
        "morning": "sleep",
        "evening": "tonight",
        "experiment": "effect",
        "event": "why",
    }
    text = answer(home, kind + " report " + questions.get(kind, ""))
    hours = {"weekly": 168, "monthly": 720, "daily": 24, "morning": 12}.get(kind)
    if hours:
        end = int(time.time()) // 3600
        for eid, m in home.c["rooms"].items():
            vals = [
                home.rows[i][eid] for i in range(end - hours, end) if eid in home.rows.get(i, {})
            ]
            if vals and hours >= m["window"]:
                text += f" {m['name']} • last {hours} hours, {len(vals)} reported. Mean {mean(vals):.2f}, maximum hourly mean {max(vals):.2f} pCi/L."
    now = int(time.time())
    if external:
        extra = await enhance(home, kind)
        if extra:
            text += " " + extra
    doc = {"kind": kind, "text": text}
    stamp = max(home.mem.get("report_time", 0) + 1, now)
    home.mem["report_time"] = stamp
    await home.worker(home.db.put, "report", {stamp: doc})
    home.mem["last_report"] = doc
    home.hass.bus.async_fire("radon_intelligence_report", {"entry_id": home.id, **doc})
    return doc


async def scheduled(home, now, change):
    t = datetime.fromtimestamp(now, home.tz)
    c = home.c
    todo = {
        "morning": t.hour == c.get("morning", 7),
        "evening": t.hour == c.get("evening", 19),
        "daily": t.hour == 20,
        "weekly": t.weekday() == 6 and t.hour == 9,
        "monthly": t.day == 1 and t.hour == 9,
        "event": change,
    }
    for kind in c.get("reports", ["weekly", "monthly", "event", "experiment"]):
        if todo.get(kind) and (kind == "event" or home.mem.get(kind) != t.date().isoformat()):
            home.mem[kind] = t.date().isoformat()
            await report(home, kind, c.get("auto_ai", False))
