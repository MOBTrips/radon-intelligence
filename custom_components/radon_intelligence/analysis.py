"""Worker-side historical analysis, exposure proxies and shadow replay."""

from datetime import datetime
from statistics import mean, median

from .learning import associations, effects, feature_rows, predict, train
from .rules import HORIZONS, averages, control, thresholds, within


def review_target(series, cfg):
    """Compare earlier warning against extra requests, with no causal assumption."""
    target = cfg.get("target", 1.65)
    band = cfg.get("band", 0.15)
    watch = thresholds(cfg)[0]
    if cfg["window"] > 1 or target - 0.1 <= max(band, 0.2):
        return None
    # Score non-overlapping 3-hour snapshots ending at an observed watch reading.
    pairs = [
        (v, series[t + 3])
        for t, v in sorted(series.items())
        if t % 3 == 0 and t + 3 in series and v < watch
    ]
    if len(pairs) < 240 or sum(y >= watch for v, y in pairs) < 20:
        return None
    extra = [y for v, y in pairs if target + band - 0.1 < v <= target + band]
    captured = sum(y >= watch for y in extra)
    return {
        "pairs": len(pairs),
        "extra": len(extra),
        "captured": captured,
        "alternative": round(target - 0.1, 2),
        "consider": captured >= 5 and captured * 2 >= len(extra),
    }


def analyze(rows, c, now, installed, tz, prior=None, compare=True, only=None):
    end = now // 3600
    rows = {t: r for t, r in sorted(rows.items()) if t < end}
    out = {}
    for room, meta in c["rooms"].items():
        if only and room != only:
            continue
        cfg = {**c, **meta}
        length = meta["window"]
        series = {t: r[room] for t, r in rows.items() if room in r}
        occupied = []
        for t, v in series.items():
            if t < end - 720:
                continue
            occ = rows[t].get(room + ":occupancy", rows[t].get("occupancy"))
            if (
                occ is None
                and c.get("sleep")
                and "occupancy" not in c
                and "occupancy" not in meta.get("inputs", {})
                and "occupancy" not in c.get("floor_inputs", {}).get(meta["floor"], {})
            ):
                occ = within(datetime.fromtimestamp(t * 3600, tz).hour, c["bed"], c["wake"])
            if occ:
                occupied.append(v)
        recent = [v for t, v in series.items() if t >= end - 168]
        earlier = [v for t, v in series.items() if end - 840 <= t < end - 168]
        drift = (
            len(recent) >= 135
            and len(earlier) >= 536
            and abs(median(earlier) - median(recent)) > 0.5
        )
        m = train(
            rows,
            room,
            length,
            thresholds(cfg)[0],
            c["profile"],
            None if compare else (prior or {}).get(room, {}).get("models"),
        )
        out[room] = {
            "averages": averages(series, end, length, installed),
            "occupied": round(mean(occupied), 4) if occupied and length <= 1 else None,
            "occupied_hours": len(occupied),
            "occupied_above": sum(v >= thresholds(cfg)[0] for v in occupied),
            "drift": drift,
            "models": m,
            "effects": effects(rows, room, c.get("watts", 10), length),
            "target_review": review_target(series, cfg),
            "hours": len(series),
            "factors": associations(rows, room),
            "baseline": median(earlier or recent) if earlier or recent else None,
        }
    return out


def project(rows, room, meta, v, env, models, now, level, tz, c):
    t = now // 3600
    samples = {
        i: rows[i]
        for i in (t - 1, t - 3, t - 6, t - 12, t - 18, t - 21, t - 23, t - 24, t - 48, t - 168)
        if i in rows
    }
    samples[t] = {**env, room: v}
    x = feature_rows(samples, room)[t]
    pro = predict(models, x, level, now)
    peak = max(pro, key=lambda h: pro[h]["value"])
    # Sparse horizon interpolation only. Never label as a measured average.
    extra = {"peak_time": pro[peak]["due"], "peak": pro[peak]["value"]}
    if all(p["reliable"] for p in pro.values()) and meta["window"] <= 1:
        ys = [v]
        for h in HORIZONS:
            a = len(ys) - 1
            start = ys[-1]
            ys.extend(
                start + (pro[str(h)]["value"] - start) * i / (h - a) for i in range(1, h - a + 1)
            )
        extra["hours_above"] = sum(y >= level for y in ys[1:])
        extra["day_mean"] = round(mean(ys[1:]), 4)
        if c.get("sleep"):
            sleep = [
                y
                for i, y in enumerate(ys[1:], 1)
                if within(datetime.fromtimestamp(now + 3600 * i, tz).hour, c["bed"], c["wake"])
            ]
            if sleep:
                extra["overnight"] = round(mean(sleep), 4)
    return {
        "forecast": pro,
        "issued": now,
        "seasonal": [x.get(f"lag_{24 - h or 24}") for h in HORIZONS],
        **extra,
    }


def replay(rows, c):
    mem = {}
    summary = {
        "hours": 0,
        "observed_running": 0,
        "requested": 0,
        "blocked": 0,
        "missing": 0,
        "different": 0,
    }
    last = None
    for h, r in sorted(rows.items()):
        if last != h - 1:
            mem = {}
        last = h
        if "power" not in r or any(e not in r for e in c["monitors"]):
            summary["missing"] += 1
            continue
        env = dict(r)
        # No unrecorded binary permission may be inferred as true.
        p = control(h * 3600, c, mem, env, [r[e] for e in c["monitors"]])
        running = r["power"] >= c.get("watts", 10)
        summary["hours"] += 1
        summary["observed_running"] += running
        summary["requested"] += p["demand"]
        summary["blocked"] += p["demand"] and not p["permitted"]
        summary["different"] += p["demand"] != running
    return summary


def energy(rows, watts, price):
    hours = [r["power"] for r in rows.values() if "power" in r]
    kwh = sum(hours) / 1000
    return {
        "kwh": round(kwh, 3) if hours else None,
        "observed_hours": len(hours),
        "running_hours": sum(v >= watts for v in hours),
        "cost": round(kwh * price, 2) if price and hours else None,
    }
