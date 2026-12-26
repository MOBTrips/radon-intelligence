"""Five years of hourly rows plus full retained 15 min issues at steady state."""

import random
import sys
import tempfile
import time
import zlib
from pathlib import Path

sys.path.insert(0, ".")
from custom_components.radon_intelligence.archive import Archive

R = random.Random(151)


def val():
    return round(R.random() * 3, 4)


rooms = ["sensor.test_monitor_room_" + str(n) for n in range(3)]


def hourly():
    return {
        k: val()
        for k in [
            *rooms,
            "power",
            "co2",
            "humidity",
            "temperature",
            "dew_point",
            "wind",
            "airflow",
            "outside_temperature",
            "outside_humidity",
            "pressure",
            "barometer",
            "rain",
            "rpm",
            "aqi",
            "hvac_temperature",
            "hvac_humidity",
        ]
    }


def issue():
    return {r: [val(), *[[val() for _ in range(5)] for j in range(4)]] for r in rooms}


def weather():
    return {
        f"wx{h}_{k}": val()
        for h in (1, 3, 6, 12, 24)
        for k in ("temperature", "wind", "humidity", "probability")
    }


with tempfile.TemporaryDirectory() as tmp:
    db = Archive(tmp, "synthetic")
    db.init()
    start = time.monotonic()
    now = 1800000000
    for k, days, step, fn in [
        ("hour", 1825, 3600, hourly),
        ("issue", 730, 900, issue),
        ("weather", 730, 3600, weather),
        ("detail", 90, 900, hourly),
    ]:
        for i in range(0, days * 86400, 1000 * step):
            db.put(k, {now - j: fn() for j in range(i, min(i + 1000 * step, days * 86400), step)})
    print(db.maintenance(now, {}))
    packed = len(zlib.compress(db.path.read_bytes()))
    print(
        f"Archive {db.size() / 1e6:.2f} MB, compressed {packed / 1e6:.2f} MB in {time.monotonic() - start:.1f} s"
    )
    assert db.size() < 100000000 and packed < 50000000
    target = Archive(Path(tmp) / "restore", "second")
    target.init()
    cursor = ["", -1]
    encoded = []
    batches = 0
    while cursor:
        page = db.page(cursor)
        encoded.extend(target.encode(page["rows"]))
        batches += 1
        cursor = page["next"]
    target.replace(encoded)
    restored = target.maintenance(now, {})
    assert len(encoded) == 1825 * 24 + 730 * 96 + 730 * 24 + 90 * 96
    assert restored["bytes"] < 100_000_000
    assert target.page(["", -1]) == db.page(["", -1])
    assert target.get("hour", now - 86400) == db.get("hour", now - 86400)
    print("Restored", len(encoded), "records in", batches, "pages.", restored["bytes"], "bytes")
