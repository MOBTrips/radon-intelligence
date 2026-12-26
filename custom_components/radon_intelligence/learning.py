"""Forward-only, bounded numerical model comparison and observational matching."""

from math import sqrt
from statistics import mean, stdev

import numpy as np

from .rules import HORIZONS


def feature_rows(rows, room):
    # row keys are absolute hour starts. Do not fill missing radon targets.
    out = {}
    for t, row in rows.items():
        if room not in row:
            continue
        x = {k: v for k, v in row.items() if "." not in k and ":" not in k}
        for k, v in row.items():
            if k.startswith(room + ":"):
                x[k.split(":")[-1]] = v
        x["latest"] = row[room]
        x["cycle_sin"] = float(np.sin(t * np.pi / 12))
        x["cycle_cos"] = float(np.cos(t * np.pi / 12))
        peers = [
            v for k, v in row.items() if k.startswith("sensor.") and ":" not in k and k != room
        ]
        if peers:
            x["peers"] = mean(peers)
        for lag in (1, 3, 6, 12, 18, 21, 23, 24, 48, 168):
            prev = rows.get(t - lag, {})
            if room in prev:
                x[f"lag_{lag}"] = prev[room]
            if lag in (3, 6, 24):
                for key in (
                    "wind",
                    "airflow",
                    "pressure",
                    "barometer",
                    "co2",
                    "humidity",
                    "temperature",
                    "power",
                    "outside_temperature",
                    "outside_humidity",
                ):
                    val = prev.get(room + ":" + key, prev.get(key))
                    if val is not None and key in x:
                        x[f"{key}_{lag}h_change"] = x[key] - val
        out[t] = x
    return out


def metric(y, p, a):
    delta = y - p
    return {
        "mae": round(float(np.mean(abs(delta))), 5),
        "n": len(y),
        "misses": int(((y >= a) & (p < a)).sum()),
        "false_alarms": int(((y < a) & (p >= a)).sum()),
    }


def base(x, h):
    v = x["latest"]
    return [
        v,
        x.get(f"lag_{24 - h}", x.get("lag_24", v)) if h < 24 else x.get("lag_24", v),
        max(0, v + (v - x.get("lag_3", v)) * min(h / 3, 1)),
    ]


def fit(x, y, nonlinear):
    usable = np.isfinite(x)
    mu = np.nan_to_num(np.nanmean(np.where(usable, x, np.nan), axis=0))
    z = np.where(usable, x, mu) - mu
    sd = np.maximum(np.std(z, axis=0), 1e-6)
    z = np.clip(z / sd, -4, 4)
    if nonlinear:
        z = np.column_stack([z, np.maximum(z, 0) ** 2])
    b = np.linalg.solve(z.T @ z + np.eye(z.shape[1]) * max(8, len(x) * 0.025), z.T @ (y - y.mean()))
    return [mu.tolist(), sd.tolist(), float(y.mean()), b.tolist()]


def apply(fit, x):
    mu, sd, bias, b = fit
    z = np.clip((np.where(np.isfinite(x), x, mu) - mu) / sd, -4, 4)
    if len(b) > len(mu):
        z = np.column_stack([z, np.maximum(z, 0) ** 2])
    return np.maximum(0, z @ b + bias)


def train(rows, room, window=1, threshold=2, profile="Balanced", previous=None):
    """Train, select on validation, score on untouched test. Purge crossing targets."""
    features = feature_rows(rows, room)
    times = sorted(features)
    if len(times) < 240:
        return {}
    allkeys = set().union(*(features[t].keys() for t in times[: int(len(times) * 0.55)]))
    result = {}
    for h in HORIZONS:
        ts = np.array([t for t in times if t + h in features])
        if len(ts) < 220:
            continue
        b1, b2 = ts[int(len(ts) * 0.55)], ts[int(len(ts) * 0.78)]
        train_idx = ts + h + max(1, window) - 1 < b1
        valid_idx = (ts >= b1) & (ts + h + max(1, window) - 1 < b2)
        test_idx = ts >= b2
        if train_idx.sum() < 120 or valid_idx.sum() < 32 or test_idx.sum() < 32:
            continue
        # Only use archived weather snapshots available at forecast issue.
        keys = sorted(k for k in allkeys if not k.startswith("wx") or k.startswith(f"wx{h}_"))
        x = np.array([[features[t].get(k, np.nan) for k in keys] for t in ts], dtype=float)
        keep = np.isfinite(x[train_idx]).mean(axis=0) > 0.55
        keys = [k for k, use in zip(keys, keep) if use]
        x = x[:, keep]
        y = np.array([features[t + h]["latest"] for t in ts])
        estimates = dict(
            zip(
                ["persistence", "seasonal", "trend"], np.array([base(features[t], h) for t in ts]).T
            )
        )
        models = {}
        for name in ["ridge", "nonlinear"]:
            if name == "nonlinear" and (profile == "Lightweight" or train_idx.sum() < 384):
                continue
            models[name] = fit(x[train_idx], y[train_idx], name == "nonlinear")
            estimates[name] = apply(models[name], x)
        estimates["ensemble"] = np.mean([estimates[n] for n in ["persistence", *models]], axis=0)
        local = [i for i, k in enumerate(keys) if k.startswith(("lag_", "cycle_")) or k == "latest"]
        local_fit = fit(x[train_idx][:, local], y[train_idx], False)
        estimates["room_only"] = apply(local_fit, x[:, local])
        errors = {k: float(np.mean(abs(y[valid_idx] - p[valid_idx]))) for k, p in estimates.items()}
        baseline = min(("persistence", "seasonal"), key=errors.get)
        selected = min(errors, key=errors.get)
        if errors[selected] > 0.97 * errors[baseline]:
            selected = baseline
        last = (previous or {}).get(str(h), {}).get("model")
        if last in estimates:
            selected = last
        scores = {k: metric(y[test_idx], p[test_idx], threshold) for k, p in estimates.items()}
        p = estimates[selected]
        valid = y[valid_idx] - p[valid_idx]
        resid = y[test_idx] - p[test_idx]
        score = scores[selected]
        skill = score["mae"] < 0.97 * min(scores[n]["mae"] for n in ("persistence", "seasonal"))
        model = selected if skill or selected in ("seasonal", "persistence") else "persistence"
        if model != selected:
            valid = y[valid_idx] - estimates[model][valid_idx]
            resid = y[test_idx] - estimates[model][test_idx]
        # Non-overlapping residual sample for interval calibration.
        spacing = max(h, window, 1)

        def sample(mask, values):
            last_t = -(10**12)
            for t, v in zip(ts[mask], values):
                if t - last_t >= spacing:
                    yield round(float(v), 5)
                    last_t = t

        cal = list(sample(valid_idx, valid))
        audit = list(sample(test_idx, resid))
        width = (
            float(np.quantile(np.abs(cal), 0.9)) if len(cal) >= 30 and len(audit) >= 20 else None
        )
        coverage = sum(abs(v) <= width for v in audit) / len(audit) if width is not None else None
        if model == "room_only":
            x = x[:, local]
            keys = [keys[i] for i in local]
            models = {"room_only": None}
        winner = {
            "model": model,
            "candidate": selected,
            "scores": scores,
            "skill": skill,
            "cal": cal[-300:],
            "width": width,
            "coverage": coverage,
            "audit_n": len(audit),
            "keys": keys,
            "fits": {n: fit(x, y, n == "nonlinear") for n in models if model in (n, "ensemble")},
            "trained_through": int(ts[-1] + h),
            "test_from": int(b2),
            "samples": len(ts),
        }
        result[str(h)] = winner
    return result


def predict(models, x, threshold, now):
    result = {}
    for h in HORIZONS:
        m = models.get(str(h), {})
        vals = dict(zip(("persistence", "seasonal", "trend"), base(x, h)))
        keys = m.get("keys", [])
        values = np.array([[x.get(k, np.nan) for k in keys]], dtype=float)
        ok = not keys or np.isfinite(values).mean() >= 0.70
        if ok:
            for n, f in m.get("fits", {}).items():
                vals[n] = float(apply(f, values)[0])
            if m.get("fits"):
                vals["ensemble"] = mean([vals[n] for n in ("persistence", *m["fits"])])
        name = m.get("model", "persistence") if ok else "persistence"
        if name not in vals or (name == "seasonal" and f"lag_{24 - h or 24}" not in x):
            name = "persistence"
            ok = False
        v = round(vals[name], 4)
        p = {"value": v, "model": name, "due": now + 3600 * h, "reliable": False}
        if m and ok:
            p.update(
                m["scores"][name], skill=m["skill"], coverage=m["coverage"], audit_n=m["audit_n"]
            )
            if m["width"] is not None:
                p.update(low=max(0, v - m["width"]), high=v + m["width"])
                if m["coverage"] >= 0.8 and len(m["cal"]) >= 50:
                    p["probability"] = round(mean(int(v + r >= threshold) for r in m["cal"]), 3)
                    p["reliable"] = m["skill"]
        result[str(h)] = p
    return result


def associations(rows, room):
    """Differences from yesterday, paired against conditions six hours earlier."""
    points = {}
    for t, r in rows.items():
        if room not in r or room not in rows.get(t - 24, {}):
            continue
        y = r[room] - rows[t - 24][room]
        for k, v in rows.get(t - 6, {}).items():
            prior = rows.get(t - 30, {}).get(k)
            if prior is not None and "." not in k and not k.startswith("wx"):
                points.setdefault(k, []).append((v - prior, y))
    out = []
    for k, p in points.items():
        x, y = np.array(p).T
        if len(p) >= 72 and np.std(x) > 1e-6 and np.std(y) > 1e-6:
            out.append({"factor": k, "r": round(float(np.corrcoef(x, y)[0, 1]), 3), "n": len(p)})
    return sorted(out, key=lambda x: -abs(x["r"]))[:8]


def effects(rows, room, watts=10, window=1):
    """Matched observational starts versus off periods. Exclude sparse/overlapping pairs."""
    if window > 1:
        return {}
    groups = {}
    for t in sorted(rows):
        seq = [rows.get(i, {}) for i in range(t - 3, t + 7)]
        if any(room not in s or "power" not in s for s in seq):
            continue
        if any(s["power"] >= watts for s in seq[:3]):
            continue
        run = 0
        for s in seq[3:]:
            if s["power"] < watts:
                break
            run += 1
        if not run and any(s["power"] >= watts for s in seq[3:]):
            continue
        if run and any(s["power"] >= watts for s in seq[3 + run :]):
            continue
        pre = seq[2]
        a = [pre[room], pre[room] - seq[0][room]]
        for k, scale in [
            ("outside_temperature", 10),
            ("humidity", 12),
            ("wind", 5),
            ("co2", 400),
            ("airflow", 1000),
        ]:
            if k in pre:
                a.append(pre[k] / scale)
        key = tuple(
            k for k in ("outside_temperature", "humidity", "wind", "co2", "airflow") if k in pre
        )
        if len(key) < 2:
            continue
        groups.setdefault(key, []).append(
            (t, run, np.array(a), np.array([s[room] - pre[room] for s in seq[3:]]))
        )
    pairs = {}
    for g in groups.values():
        controls = [s for s in g if s[1] == 0]
        if not controls:
            continue
        matrix = np.stack([s[2] for s in controls])
        times = np.array([s[0] for s in controls])
        used = []
        for t, run, x, y in g:
            if not run or any(abs(t - u) < 10 for u in used):
                continue
            dist = np.linalg.norm(matrix - x, axis=1)
            dist[
                (np.abs(times - t) > 60 * 24)
                | (np.abs(times - t) < 10)
                | (np.abs((times - t + 12) % 24 - 12) > 4)
            ] = np.inf
            dist[np.abs(matrix[:, 0] - x[0]) > 0.25] = np.inf
            for i in np.argsort(dist):
                if dist[i] > 1:
                    break
                if any(abs(times[i] - u) < 10 for u in used):
                    continue
                used.extend([t, times[i]])
                pairs.setdefault(str(run) if run < 3 else "3+", []).append(y - controls[i][3])
                break
    out = {}
    for k, points in pairs.items():
        n = len(points)
        delta = [float(mean(p[1:4])) for p in points]
        avg = mean(delta)
        radius = 2.1 * stdev(delta) / sqrt(n) if n >= 12 else None
        out[k] = dict(
            n=n,
            delta=round(avg, 4),
            margin=round(radius, 4) if radius is not None else None,
            evidence="inconclusive"
            if radius is None or abs(avg) <= radius
            else "lower"
            if avg < 0
            else "higher",
            response=np.mean(points, axis=0).round(4).tolist(),
        )
    return out
