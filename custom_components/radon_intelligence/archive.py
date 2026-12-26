"""Local archive. One file per entry with a shared allocation. Worker thread only."""

import json
import sqlite3
import threading
import zlib
from contextlib import closing
from pathlib import Path
from statistics import mean

from .rules import HORIZONS

_WRITE = threading.Lock()


def pack(v):
    return zlib.compress(json.dumps(v, separators=(",", ":"), allow_nan=False).encode(), 3)


def unpack(b):
    return json.loads(zlib.decompress(b))


class Archive:
    def __init__(self, directory, entry, budget=100):
        self.root = Path(directory)
        self.path = self.root / (entry + ".sqlite")
        self.budget = int(budget * 1_000_000)

    def open(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def init(self):
        self.root.mkdir(mode=0o700, exist_ok=True, parents=True)
        with closing(self.open()) as db:
            db.execute("PRAGMA auto_vacuum=INCREMENTAL")
            db.executescript("""CREATE TABLE IF NOT EXISTS log(k TEXT,t INTEGER,v BLOB,PRIMARY KEY(k,t));
            PRAGMA user_version=1;""")
            if db.execute("pragma quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("Integrity failure")

    def size(self):
        return sum(f.stat().st_size for f in self.root.glob("*.sqlite*") if f.exists())

    def put(self, k, records):
        if not records:
            return
        prepared = [(k, int(t), pack(d)) for t, d in records.items()]
        with _WRITE, closing(self.open()) as db, db:
            reserve = 0 if k == "state" else 500000
            page_size = db.execute("PRAGMA page_size").fetchone()[0]
            remaining = self.budget - reserve - self.size() + self.path.stat().st_size
            if remaining < page_size:
                return
            pages = remaining // page_size
            capped = db.execute(f"PRAGMA max_page_count={pages}").fetchone()[0]
            if capped > pages and k != "state":
                return
            try:
                db.executemany("INSERT OR REPLACE INTO log VALUES(?,?,?)", prepared)
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode != sqlite3.SQLITE_FULL or k == "state":
                    raise
                db.rollback()

    def get(self, k, a=0, b=2**50):
        with closing(self.open()) as db:
            return {
                t: unpack(v)
                for t, v in db.execute(
                    "SELECT t,v FROM log WHERE k=? AND t>=? AND t<? ORDER BY t", (k, a, b)
                )
            }

    def latest_model(self):
        with closing(self.open()) as db:
            for row in db.execute("SELECT v FROM log WHERE k='model' ORDER BY t DESC LIMIT 2"):
                try:
                    model = unpack(row[0])
                    if isinstance(model, dict) and all(
                        isinstance(v, dict) and "models" in v for v in model.values()
                    ):
                        return model
                except ValueError, zlib.error:
                    continue
        return {}

    def reset(self, kinds):
        with closing(self.open()) as db, db:
            db.executemany("DELETE FROM log WHERE k=?", [(k,) for k in kinds])

    def daily(self, now, monitors, threshold):
        """Compact summary of yesterday in UTC including scored issue cohorts."""
        end = now // 86400 * 86400
        start = end - 86400
        hours = self.get("hour", start, end)
        daily = {}
        for e in monitors:
            values = [r[e] for r in hours.values() if e in r]
            if values:
                daily[e] = [len(values), round(mean(values), 4), max(values)]
        # Wait a full day beyond the last issue so 24 hour targets have matured.
        issues = self.get("issue", start - 86400, end)
        outcomes = {t: {e: v[0] for e, v in row.items()} for t, row in issues.items()}
        perf, _ = score_live({t: r for t, r in issues.items() if t < start}, outcomes, threshold)
        self.put(
            "summary",
            {start: {"measurements": daily, "previous_day_forecasts": perf, "bytes": self.size()}},
        )

    def maintenance(self, now, days):
        spans = {
            "hour": 1825,
            "weather": 730,
            "issue": 730,
            "report": 730,
            "detail": 90,
            "usage": 90,
            "run": 1825,
        }
        with closing(self.open()) as db:
            with db:
                for k, default in spans.items():
                    db.execute(
                        "DELETE FROM log WHERE k=? AND t<?", (k, now - days.get(k, default) * 86400)
                    )
                db.execute(
                    "DELETE FROM log WHERE k='model' AND t NOT IN (SELECT t FROM log WHERE k='model' ORDER BY t DESC LIMIT 2)"
                )
            if self.size() > 0.90 * self.budget:
                for kind in ("detail", "report", "weather", "issue", "hour"):
                    with db:
                        db.execute(
                            "DELETE FROM log WHERE k=? AND t<? AND t IN (SELECT t FROM log WHERE k=? ORDER BY t LIMIT 4096)",
                            (kind, now - 7 * 86400, kind),
                        )
                    db.execute("PRAGMA incremental_vacuum(4096)").fetchall()
                    if self.size() < 0.82 * self.budget:
                        break
            db.execute("PRAGMA incremental_vacuum(1024)").fetchall()
            usage = dict(db.execute("SELECT k,sum(length(v)) FROM log GROUP BY k"))
        summary = self.get("summary", now - 7 * 86400)
        before = next(iter(summary.values()), {}).get("bytes", self.size())
        return {
            "growth": self.size() - before,
            "bytes": self.size(),
            "cap": self.budget,
            "payload": usage,
            "warning": self.size() >= 0.75 * self.budget,
        }

    def export(self):
        with closing(self.open()) as db:
            return [
                [k, t, unpack(v)]
                for k, t, v in db.execute(
                    "SELECT k,t,v FROM log WHERE k NOT IN ('state','model','usage')"
                )
            ]

    def page(self, cursor):
        k, t = cursor
        with closing(self.open()) as db:
            rows = db.execute(
                "SELECT k,t,v FROM log WHERE (k,t)>(?,?) AND k NOT IN ('state','model','usage') ORDER BY k,t LIMIT 501",
                (str(k), int(t)),
            ).fetchall()
        return {
            "rows": [[k, t, unpack(v)] for k, t, v in rows[:500]],
            "next": list(rows[499][:2]) if len(rows) > 500 else None,
        }

    def restore(self, data):
        self.replace(self.encode(data))

    def encode(self, data):
        if len(data) > 250000:
            raise ValueError("Archive too large")
        encoded = []
        for k, t, v in data:
            if (
                k
                not in (
                    "hour",
                    "weather",
                    "issue",
                    "report",
                    "detail",
                    "run",
                    "result",
                    "event",
                    "summary",
                )
                or type(t) is not int
                or not isinstance(v, dict)
            ):
                raise ValueError("Invalid archive")
            encoded.append((k, t, pack(v)))
        return encoded

    def replace(self, encoded):
        if len(encoded) > 250000 or len({(k, t) for k, t, _ in encoded}) != len(encoded):
            raise ValueError("Invalid record count")
        if sum(len(v) + 48 for k, t, v in encoded) + self.size() > self.budget * 0.9:
            raise ValueError("Insufficient budget")
        with closing(self.open()) as db, db:
            db.execute("DELETE FROM log")
            db.executemany("INSERT INTO log VALUES(?,?,?)", encoded)

    def remove(self):
        for suffix in ("", "-wal", "-shm", "-journal"):
            Path(str(self.path) + suffix).unlink(missing_ok=True)


def issued(rooms):
    # Compact immutable values. Re-evaluate with recorded actual at deadline.
    return {
        room: [
            s["value"],
            [s["forecast"][str(h)]["value"] for h in HORIZONS],
            s.get("seasonal", []),
            [s["forecast"][str(h)].get("low") for h in HORIZONS],
            [s["forecast"][str(h)].get("high") for h in HORIZONS],
        ]
        for room, s in rooms.items()
        if s.get("forecast")
    }


def score_live(issues, actuals, threshold=2):
    stats = {}
    chart = {}
    for stamp, rooms in issues.items():
        for room, (v, ps, seasonal, lower, upper) in rooms.items():
            for i, h in enumerate(HORIZONS):
                due = stamp + h * 3600
                # Exact matching only. Never interpolate missing observations.
                y = actuals.get(due, {}).get(room)
                if y is None:
                    continue
                p = ps[i]
                s = stats.setdefault(room, {}).setdefault(
                    str(h),
                    dict(
                        n=0,
                        mae=0,
                        persistence=0,
                        seasonal=0,
                        seasonal_n=0,
                        inside=0,
                        interval_n=0,
                        miss=0,
                        false=0,
                    ),
                )
                s["n"] += 1
                s["mae"] += abs(y - p)
                s["persistence"] += abs(v - y)
                if seasonal and seasonal[i] is not None:
                    s["seasonal"] += abs(seasonal[i] - y)
                    s["seasonal_n"] += 1
                if lower[i] is not None:
                    s["interval_n"] += 1
                    s["inside"] += int(lower[i] <= y <= upper[i])
                level = threshold.get(room, 2) if isinstance(threshold, dict) else threshold
                s["miss"] += int(y >= level > p)
                s["false"] += int(p >= level > y)
                chart.setdefault(room, {}).setdefault(str(h), []).append([due, p, y])
    for room, entries in stats.items():
        for h, s in entries.items():
            for k in ("mae", "persistence", "seasonal"):
                n = s["seasonal_n"] if k == "seasonal" else s["n"]
                s[k] = round(s[k] / n, 4) if n else None
            s["coverage"] = round(s["inside"] / s["interval_n"], 3) if s["interval_n"] else None
            s["validated"] = (
                s["n"] >= 50
                and s["seasonal_n"] == s["n"]
                and s["mae"] < 0.97 * min(s["persistence"], s["seasonal"])
                and s["interval_n"] >= 30
                and s["coverage"] >= 0.8
            )
    return stats, chart
