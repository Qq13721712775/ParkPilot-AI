"""Read the checked attraction register and request dated forecasts in batches."""
import csv
import math
import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(os.environ.get("PARKPILOT_ROOT", Path(__file__).resolve().parents[3]))
DATA = ROOT / "attractions"
PREDICT = os.getenv("PREDICTION_URL", "http://127.0.0.1:8001/predict")
LOCAL = ZoneInfo("Europe/Berlin")


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


RIDES = {int(r["ride_key"]): r for r in rows(DATA / "Attractions.csv")}
DISTANCE = {int(row["ride_key"]): {int(k): int(v) for k, v in row.items() if k != "ride_key"}
            for row in rows(DATA / "Walking_distances_m.csv")}
POPULAR = {int(r["ride_key"]) for r in rows(ROOT / "data/Tables/13_ride_groups.csv")
           if r["Group"] == "Higher demand"}
WATER = {6, 30, 79, 89, 90}
if set(DISTANCE) != {0, *RIDES} or any(set(row) != set(DISTANCE) for row in DISTANCE.values()):
    raise ValueError("Check the walking matrix against the ride register.")


def name(key):
    return RIDES[key]["official_name"] if key else "Main entrance"


def clock(minute):
    return f"{minute // 60:02d}:{minute % 60:02d}"


def minutes(value):
    hour, minute = map(int, value.split(":"))
    return hour * 60 + minute


def today():
    return datetime.now(LOCAL).date()


class Visit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: date | None = Field(None, ge=date(2024, 1, 1))
    start: int | None = Field(None, ge=0, lt=1440)
    at_opening: bool = False
    duration: int | None = Field(None, gt=0, le=1440)
    end: int | None = Field(None, gt=0, lt=1440)
    full_day: bool = False
    morning: bool = False
    must: list[int] = Field(default_factory=list, max_length=50)
    optional: list[int] = Field(default_factory=list, max_length=35)
    exclude: list[int] = Field(default_factory=list, max_length=35)
    completed: list[int] = Field(default_factory=list, max_length=35)
    origin: int = 0
    only: bool = False
    choose: bool = False
    water_free: bool = False
    child: bool = False
    age: int | None = Field(None, ge=0, le=120)
    height: float | None = Field(None, gt=0, le=270)
    alone: bool = False
    slow: bool = False
    rest: int = Field(0, ge=0, le=720)
    count: int | None = Field(None, ge=1, le=100)

    @model_validator(mode="after")
    def valid(self):
        if self.origin not in DISTANCE or any(k not in RIDES for k in
                                             self.must + self.optional + self.exclude + self.completed):
            raise ValueError("Unknown attraction ID.")
        if self.duration and self.end is not None:
            raise ValueError("Choose a duration or a departure time.")
        return self


def restriction(v, key):
    r = RIDES[key]
    if key in v.exclude or (v.water_free and key in WATER):
        return "excluded by your preferences"
    if key in v.completed:
        return "already visited"
    if v.age is not None and v.age < int(r["min_age_years"] or 0):
        return f"minimum age {r['min_age_years']} years"
    if v.height is not None:
        if v.height < int(r["min_height_cm"] or 0):
            return f"minimum height {r['min_height_cm']} cm"
        if r["max_height_cm"] and v.height > int(r["max_height_cm"]):
            return f"maximum height {r['max_height_cm']} cm"
    if v.alone and needs_adult(v, key):
        return "an accompanying adult is required"
    return ""


def needs_adult(v, key):
    r = RIDES[key]
    return ((v.age is not None and v.age < int(r["adult_if_under_age"] or 0)) or
            (v.height is not None and v.height < int(r["adult_if_under_cm"] or 0)))


def visit_minutes(key):
    # Five minutes is a planning allowance for Poppy Towers, whose duration is unpublished.
    return math.ceil(int(RIDES[key]["ride_time_seconds"] or 300) / 60) + 3


class Forecast:
    def __init__(self, day, ids, times=None):
        self.day = day.isoformat()
        self.ids = list(dict.fromkeys(ids))
        self.times = times or list(range(540, 1140, 10))
        payload = dict(visit_date=self.day, ride_ids=self.ids, arrival_times=list(map(clock, self.times)))
        response = requests.post(PREDICT, json=payload, timeout=(3, 25))
        response.raise_for_status()
        data = response.json()
        if data["visit_date"] != self.day or data["time_zone"] != "Europe/Berlin":
            raise ValueError("Inconsistent forecast date.")
        self.hours = data["hours"]
        self.opens = minutes(data["opens"]) if data["opens"] else None
        self.closes = minutes(data["minimum_close"]) if data["minimum_close"] else None
        self.missing = data["missing_indicators"]
        self.lookup = {}
        for row in data["predictions"]:
            slot = minutes(row["slot"])
            val = row["estimated_wait_minutes"]
            if slot != minutes(row["arrival"]) // 10 * 10 or (val is not None and not 0 <= val <= 1440):
                raise ValueError("Invalid forecast.")
            self.lookup[row["ride_id"], slot] = (val if row["status"] == "Ready" else None, row["status"])
        if any((k, t // 10 * 10) not in self.lookup for k in self.ids for t in self.times):
            raise ValueError("Incomplete forecast.")

    def get(self, key, minute):
        return self.lookup.get((key, minute // 10 * 10), (None, "Outside the forecast window"))

    def label(self):
        if self.opens is None:
            return f"{self.day} · {next(iter(self.lookup.values()))[1]}. Please choose another date."
        label = f"{self.day} · {self.hours} · {clock(self.opens)} to at least {clock(self.closes)} (park time)."
        if self.missing:
            label += " Some holiday dates are unknown, so estimates are less certain."
        return label
