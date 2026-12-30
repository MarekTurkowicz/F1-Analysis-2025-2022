"""Proste podsumowanie techniczne, bez wyznaczania etykiet."""
import json
import math
from collections import defaultdict
from statistics import median

import pyarrow.parquet as pq

from ..runner import Context


def summarize(ctx: Context) -> int:
    minimum = ctx.options.get("min_laps", 2)
    if ctx.options.keys() - {"min_laps"} or type(minimum) is not int or minimum < 1:
        raise ValueError("summary przyjmuje wyłącznie dodatnią liczbę całkowitą min_laps")
    columns = ["DriverId", "LapNumber", "LapTime", "TrackStatus", "PitInTime", "PitOutTime"]
    laps = pq.ParquetFile(ctx.inputs["laps"]).read(columns=columns)
    times = defaultdict(list)
    for row in laps.to_pylist():
        values = times[row["DriverId"]]
        seconds = row["LapTime"]
        if (row["LapNumber"] > 1 and row["TrackStatus"] == "1"
                and row["PitInTime"] is None and row["PitOutTime"] is None
                and seconds is not None and math.isfinite(seconds) and seconds > 0):
            values.append(seconds)
    drivers = [
        {"DriverId": driver, "count": len(values),
         "median_s": round(median(values), 4) if len(values) >= minimum else None}
        for driver, values in sorted(times.items())
    ]
    report = {"batch": ctx.batch.key, "total_laps": len(laps), "drivers": drivers}
    ctx.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return len(drivers)
