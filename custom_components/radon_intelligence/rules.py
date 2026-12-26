"""Pure rules. UTC seconds, pCi/L, Celsius, m/s, hPa, W and CFM internally."""

from math import exp, isfinite, log
from statistics import mean

DOMAIN = "radon_intelligence"
HORIZONS = (1, 3, 6, 12, 24)
WINDOWS = {"3h": 3, "6h": 6, "12h": 12, "24h": 24, "7d": 168, "30d": 720, "90d": 2160, "365d": 8760}
PROFILES = {
    "More sensitive": [1.5, 2, 2, 1, 4],
    "Standard": [2, 3, 3, 2, 4],
    "Less sensitive": [3, 6, 3.5, 3, 4],
}
LEVELS = ["Below watch", "Watch", "Elevated", "High"]
MODES = [
    "Monitor Only",
    "Off",
    "Auto",
    "Predictive Auto",
    "Manual On",
    "Vacation",
    "Experiment",
    "Maintenance",
]
SPEED = {"Lightweight": 1800, "Balanced": 900, "Advanced": 600}
ROLES = "co2 humidity temperature pressure voc outside_temperature alternate_temperature outside_humidity dew_point wind gust direction barometer rain soil_moisture soil_temperature airflow rpm hvac_temperature hvac_humidity power aqi pm25 pm10 ozone pollen smoke occupancy opening heating cooling fan runtime ventilation intake exhaust energy hvac_mode".split()
GUARDS = "fireplace conflict fault lockout smoke".split()


def number(x):
    try:
        n = float(x)
        return n if isfinite(n) else None
    except TypeError, ValueError, OverflowError:
        return None


def normalize(role, x, u=""):
    if x in (
        "on",
        "off",
        "home",
        "not_home",
        "heat",
        "cool",
        "fan_only",
        "auto",
        "heat_cool",
        "dry",
    ):
        return (
            float(x not in ("off", "not_home"))
            if role
            in GUARDS
            + [
                "occupancy",
                "minimum",
                "prepare",
                "opening",
                "heating",
                "cooling",
                "fan",
                "ventilation",
                "intake",
                "exhaust",
                "hvac_mode",
                "rain",
            ]
            else None
        )
    v = number(x)
    if v is None:
        return None
    u = (u or "").lower().replace("³", "3").replace(" ", "").replace("μ", "µ")
    if role == "radon":
        return (
            None if v < 0 else v if u == "pci/l" else v / 37 if u in ("bq/m3", "bq/m^3") else None
        )
    if "temperature" in role or role == "dew_point":
        return (
            (v - 32) * 5 / 9
            if u in ("°f", "f")
            else v
            if u in ("°c", "c")
            else v - 273.15
            if u == "k"
            else None
        )
    if "humidity" in role:
        return v if 0 <= v <= 100 and u == "%" else None
    factors = {
        "pressure": {
            "inhg": 33.86389,
            "psi": 68.94757,
            "hpa": 1,
            "pa": 0.01,
            "kpa": 10,
            "mbar": 1,
            "mmhg": 1.33322,
        },
        "wind": {
            "m/s": 1,
            "mph": 0.44704,
            "km/h": 1 / 3.6,
            "kn": 0.51444,
            "knots": 0.51444,
            "ft/s": 0.3048,
        },
        "airflow": {"cfm": 1, "ft3/min": 1, "m3/h": 0.588578, "l/s": 2.11888, "m3/s": 2118.88},
        "power": {"w": 1, "kw": 1000},
        "energy": {"kwh": 1, "wh": 0.001},
        "rain": {"in": 25.4, "mm": 1, "in/h": 25.4, "mm/h": 1},
        "co2": {"ppm": 1},
        "pm25": {"µg/m3": 1, "ug/m3": 1},
        "pm10": {"µg/m3": 1, "ug/m3": 1},
        "runtime": {"s": 1 / 3600, "h": 1, "min": 1 / 60},
    }
    key = {"barometer": "pressure", "gust": "wind"}.get(role, role)
    if key in factors:
        f = factors[key].get(u)
        return None if f is None or v < 0 else v * f
    return None if role == "aqi" and v < 0 else v


def moisture(t, rh):
    if t is None or rh is None or not (-90 < t < 80 and 0 < rh <= 100):
        return None, None
    a = log(rh / 100) + 17.62 * t / (243.12 + t)
    return round(243.12 * a / (17.62 - a), 2), round(216.7 * 6.112 * exp(a) / (273.15 + t), 2)


def thresholds(c):
    p = c.get("sensitivity", "Standard")
    return (
        PROFILES[p]
        if p in PROFILES
        else [
            float(c.get(k, d))
            for k, d in zip(
                ("watch", "watch_h", "elevated", "elevated_h", "high"), PROFILES["Standard"]
            )
        ]
    )


def supported_minutes(effects, c):
    """Only suggest durations with evidence that fit the actual operating limits."""
    return min(
        (
            int(k) * 60
            for k, x in effects.items()
            if k.isdigit()
            and x["evidence"] == "lower"
            and c.get("min_on", 1) <= int(k) * 60 <= c.get("max_on", 60)
        ),
        default=None,
    )


def alert(s, v, now, c):
    """Missing data breaks dwell but never clears a latched alert."""
    old = s.setdefault("level", 0)
    if v is None or now - s.get("ts", now) > 125 or now < s.get("ts", now):
        for k in ("1", "2", "3", "recover"):
            s.pop(k, None)
    s["ts"] = now
    if v is None:
        return None
    a, b, d, e, f = thresholds(c)
    levels = [(a, b), (d, e), (f, 0)]
    target = 0
    for i, (x, h) in enumerate(levels, 1):
        key = str(i)
        if v < x:
            s.pop(key, None)
        elif now - s.setdefault(key, now) >= h * 3600:
            target = i
    if target > old:
        s["level"] = target
        s.pop("recover", None)
    elif old and v < levels[old - 1][0] - c.get("margin", 0.2):
        if now - s.setdefault("recover", now) >= c.get("recovery_min", 60) * 60:
            s["level"] = target
            s.pop("recover", None)
    else:
        s.pop("recover", None)
    level = s["level"]
    if (
        old != level
        or level
        and now - s.get("sent", 0) >= 3600 * c.get("repeat_" + str(level), [0, 24, 12, 6][level])
    ):
        s["sent"] = now
        return LEVELS[level] if level else "Recovered"
    return None


def averages(series, end, window, installed, coverage=0.8):
    """Keys identify UTC hour starts. Only use completed hours."""
    out = {}
    for label, length in {**WINDOWS, "since_install": end - installed}.items():
        if length < max(1, window):
            continue
        points = [series[i] for i in range(end - length, end) if i in series]
        out[label] = {
            "value": round(mean(points), 4)
            if points and len(points) >= coverage * length
            else None,
            "coverage": round(len(points) / length, 3),
        }
    return out


def within(hour, start, end):
    return start <= hour < end if start <= end else hour >= start or hour < end


def control(now, c, mem, env, readings, predict=False, benefit=False):
    """Compute independent raw demand, permission and requested action. Never call equipment."""
    m = c.get("mode", MODES[0])
    target = c.get("target", 1.65)
    band = c.get("band", 0.15)
    known = [x for x in readings if x is not None]
    if known:
        if max(known) > target + band:
            mem["demand"] = True
        elif len(known) == len(readings) and max(known) < target - band:
            mem["demand"] = False
    measured = bool(mem.get("demand") and known)
    requests = []
    blocks = []
    if not readings or len(known) < len(readings):
        blocks.append("Radon source missing")
    for g in GUARDS:
        if c.get(g) and env.get(g) != 0:
            blocks.append(g + " active or unknown")
    for key in ("aqi", "pm25", "pm10", "pollen", "ozone"):
        if key not in c:
            continue
        v = env.get(key)
        limit = c.get(key + "_limit", 50)
        if v is None:
            blocks.append(key + " missing")
        else:
            if v > limit:
                mem[key] = True
            if v <= limit - (c.get("aqi_margin", 5) if key == "aqi" else 0):
                mem[key] = False
            if mem.get(key):
                blocks.append(key + " restriction")
    t = env.get("outside_temperature")
    rh = env.get("humidity")
    _, inside = moisture(env.get("temperature"), rh)
    dew, outside = moisture(t, env.get("outside_humidity"))
    if env.get("dew_point") is not None:
        dew = env["dew_point"]
    wet = env.get("rain")
    if c.get("moisture", True):
        if None in (inside, outside, t, dew):
            blocks.append("Moisture inputs missing")
        else:
            if outside - inside > (
                0 if rh >= c.get("humidity_limit", 60) else c.get("gain", 1.5)
            ) or dew > c.get("dew_max", 12.8):
                blocks.append("Outdoor moisture")
            if t < c.get("cold", 0):
                blocks.append("Cold duct risk")
            if t > c.get("hot", 35):
                blocks.append("Outdoor temperature")
            if c.get("drying") and rh > c.get("humidity_limit", 60) and outside < inside - 1:
                requests.append("Drying")
            if c.get("favorable") and 15.56 < t < 26.67 and dew < 12.8:
                requests.append("Favorable weather")
    if c.get("rain_block", True) and wet != 0:
        blocks.append("Rain or unknown precipitation")
    if env.get("co2") is not None:
        if env["co2"] > c.get("co2_limit", 650) + 50:
            mem["co2"] = True
        if env["co2"] < c.get("co2_limit", 650) - 50:
            mem["co2"] = False
        if mem.get("co2"):
            requests.append("CO₂")
    if measured:
        requests.append("Measured radon")
    if env.get("minimum") == 1:
        requests.append("Minimum schedule")
    if env.get("prepare") == 1 and benefit:
        requests.append("Before occupancy")
    if predict and benefit and m == "Predictive Auto":
        requests.append("Forecast")
    if m == "Manual On":
        requests.append("Manual")
    if m == "Experiment" and mem.get("experiment_until", 0) > now:
        if requests:
            blocks.append("Other ventilation demand")
        requests.append("Experiment")
    if m == "Experiment" and mem.get("experiment_until", 0) <= now:
        blocks.append("No active experiment")
    if m in ("Off", "Vacation", "Maintenance"):
        blocks.append(m)
    if c.get("require_blower") and env.get("airflow") is None:
        blocks.append("Blower feedback missing")
    if c.get("power") and env.get("power") is None:
        blocks.append("Power feedback missing")
    if mem.get("hold"):
        blocks.append(mem["hold"])
    priority = c.get(
        "priority",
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
    )
    requests.sort(key=lambda x: priority.index(x) if x in priority else 99)
    return dict(
        measured=measured,
        forecast=predict,
        demand=bool(requests),
        reason=", ".join(requests) or "No demand",
        permitted=not blocks,
        block=", ".join(blocks),
        request=bool(requests and not blocks),
        indoor_ah=inside,
        outdoor_ah=outside,
    )


def command(now, c, mem, plan, on, power, airflow):
    """A controller owns only its own verified starts. Positive opt-in is per session."""
    if not mem.get("armed") or not c.get("switch") or not c.get("commissioned"):
        return None
    owned = mem.get("start")
    if owned is not None:
        elapsed = now - owned
        if on is False and elapsed >= 10:
            mem.pop("start", None)
            mem["hold"] = "Manual override or start failed"
            return None
        if on is None:
            mem["hold"] = "Switch unavailable"
            return None
        if elapsed >= c["grace"] and (
            power is None
            or power < c["watts"]
            or c.get("require_blower")
            and (airflow is None or airflow < c["min_cfm"])
        ):
            mem["hold"] = "Equipment feedback fault"
        if elapsed >= c["max_on"] * 60:
            mem["hold"] = "Runtime limit reached"
        if (
            mem.get("hold")
            or not plan["permitted"]
            or not plan["request"]
            and elapsed >= c["min_on"] * 60
        ):
            return "turn_off"
        return None
    if (
        mem.get("hold")
        or on is not False
        or not plan["request"]
        or c["mode"] in ("Off", "Vacation", "Monitor Only", "Maintenance")
    ):
        return None
    if power is None or power >= c["watts"]:
        return None
    starts = mem.get("starts", [])
    if (
        now - mem.get("stop", now) < c["min_off"] * 60
        or sum(t > now - 3600 for t in starts) >= c["starts_hour"]
    ):
        return None
    if (
        sum(d for t, d in mem.get("runs", []) if t > now - 86400) + c["max_on"] * 60
        > c["daily"] * 60
    ):
        return None
    return "turn_on"
