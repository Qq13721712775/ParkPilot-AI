"""Replay a fixed six-hour request against held-out posted queues."""
import csv
import gzip
from datetime import date
from pathlib import Path

from visitor.park import ROOT, RIDES, Visit, Forecast, clock
from visitor.planner import optimise


def replay():
    path = ROOT / "data/Processed_Data/EuropaPark_clean.csv.gz"
    selected = {}
    readings = {}
    with gzip.open(path, "rt") as f:
        for row in csv.DictReader(f):
            if row["split"] != "Test":
                continue
            d = date.fromisoformat(row["date"])
            day = selected.setdefault((d.month, d.weekday() >= 5), d)
            if d == day:
                readings[d, int(row["ride_key"]), int(row["minute"])] = int(float(row["wait"]))
    for d in sorted(selected.values()):
        v = Visit(day=d, must=[86], duration=360, at_opening=True)
        forecast = Forecast(d, RIDES)
        p, _ = optimise(v, forecast)
        if not p:
            raise ValueError(f"Check operating window for {d}")
        now = forecast.opens
        missing = ""
        for stop in p["stops"]:
            now += stop["walk_min"]
            observation = readings.get((d, stop["ride_id"], now // 10 * 10))
            if observation is None:
                missing = f"{stop['ride_id']} at {clock(now)}"
                break
            now += observation + stop["visit_min"]
        elapsed = now + p["return_min"] - forecast.opens
        yield dict(date=d, stops=len(p["stops"]), predicted_return=p["return_at"],
                   reserve_min=p["reserve_min"], spare_min=p["spare_min"], missing=missing,
                   replay_min="" if missing else elapsed, overrun_min="" if missing else max(0, elapsed-360))


if __name__ == "__main__":
    data = list(replay())
    Path("evaluation").mkdir(exist_ok=True)
    with Path("evaluation/itinerary_replay.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=data[0])
        writer.writeheader()
        writer.writerows(data)
    print(len(data), "dates,", sum(x["overrun_min"] == 0 for x in data), "within budget,",
          sum(bool(x["missing"]) for x in data), "incomplete")
