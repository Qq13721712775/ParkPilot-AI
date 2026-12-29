"""Europa-Park day visits. Times are local to Rust, Germany."""

from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile
import os

import joblib
import numpy as np
import pandas as pd

ROOT = Path(os.getenv("PARKPILOT_DATA", Path(__file__).resolve().parents[2] / "data"))
with ZipFile(ROOT / "EuropaPark_Data.zip") as archive:
    rides = pd.read_csv(archive.open("Attractions.csv"), index_col="ride_key")
    calendar = pd.read_csv(archive.open("Calendar.csv"), index_col="date")
    holidays = pd.read_csv(archive.open("Regional_holidays.csv"), index_col="date")

model = joblib.load(ROOT / "Models" / "EuropaPark_wait.joblib")
# Prediction batches are small. Avoid starting worker pools for each ride.
for forest in [model["shared"], *model["rides"].values()]:
    forest.n_jobs = 1

SUMMER = (540, 1080)  # 09:00 to at least 18:00
WINTER = (660, 1140)  # 11:00 to at least 19:00
public = ["de_public", "fr_public", "ch_public"]
school = ["de_school", "fr_school", "ch_school"]
day_off = holidays[public].max(axis=1)


def park_hours(day):
    """Return the opening minute, minimum closing minute and calendar status."""
    key = day.isoformat()
    md = key[5:]
    if key in ("2026-12-24", "2026-12-25") or "2027-01-10" <= key < "2027-03-07":
        return None, None, "No regular day admission"
    if key < "2026-12-26":
        start = calendar.open_time.get(key)
        if pd.isna(start):
            return None, None, "No recorded hours"
        hours = SUMMER if start == "09:00" else WINTER
        return *hours, "Historical hours"
    if "2027-03-07" <= key < "2027-03-20":
        return None, None, "Check pre-opening admission"
    if md in ("12-24", "12-25"):
        return None, None, "Check Christmas opening"
    if key <= "2028-01-09":
        hours = SUMMER if "2027-03-20" <= key < "2027-11-08" else WINTER
        return *hours, "Confirmed opening hours"
    if "04-01" <= md <= "10-31":
        return *SUMMER, "Estimated opening hours"
    if md >= "11-08" or md <= "01-06":
        return *WINTER, "Estimated opening hours"
    return None, None, "Check season dates"


def entry_status(ride, day, minute, hours):
    start, end, label = hours
    if start is None:
        return label
    last = rides.at[ride, "last_regular_date"]
    if pd.notna(last) and day.isoformat() > last:
        return "Past last regular day"
    # The farewell event limits ordinary admission to about 15:00.
    if ride == 25 and day == date(2027, 1, 9) and minute >= 900:
        return "Check Euro-Mir farewell admission"
    if rides.at[ride, "season_group"] == "seasonal" and start == WINTER[0]:
        return "Outside water ride season"
    if minute < start:
        return "Before opening"
    if minute >= end:
        return "Check extended hours"
    return "Ready"


def make_features(rows, day, start, end, flags):
    """Reproduce Section 7 using only information available before the visit."""
    minute = rows.minute // 10 * 10
    x = rows[["ride_key"]].copy()
    x["weekday"] = day.weekday()
    x["weekend"] = int(day.weekday() >= 5)
    x["since_open"] = minute - start
    x["to_minimum_close"] = end - minute
    year_length = date(day.year, 12, 31).timetuple().tm_yday
    season = (day.timetuple().tm_yday - 1) / year_length
    for name, fraction in [("time", minute / 1440), ("season", season)]:
        x[name + "_sin"] = np.sin(2 * np.pi * fraction)
        x[name + "_cos"] = np.cos(2 * np.pi * fraction)
    for name, value in flags.items():
        x[name] = value
    return x[model["columns"]].astype("float32")


def ride_features(x, day, start):
    """Additional calendar inputs for the individual forests in Section 9."""
    values = x.drop(columns="ride_key")
    values["schools_off"] = values[school].sum(axis=1, min_count=3)
    values["regions_off"] = values[public].sum(axis=1, min_count=3)
    friday = day.weekday() == 4 and day_off.get((day - timedelta(days=1)).isoformat()) == 1
    monday = day.weekday() == 0 and day_off.get((day + timedelta(days=1)).isoformat()) == 1
    values["bridge"] = int(friday or monday)
    values["winter_hours"] = int(start == WINTER[0])
    values["weekday"] = pd.Categorical(values.weekday, categories=range(7))
    values = pd.get_dummies(values, columns=["weekday"], dtype="float32")
    return values.astype("float32").fillna(model["means"])


def predict_minutes(x, day, start):
    # Keep the original row index so closed rides never shift another result.
    wait = pd.Series(index=x.index, dtype=float)
    separate = x.ride_key.isin(model["rides"])
    shared = x.loc[~separate]
    if not shared.empty:
        matrix = model["encoder"].transform(shared)
        wait.loc[shared.index] = model["shared"].predict(matrix)
    if separate.any():
        inputs = ride_features(x.loc[separate], day, start)
        for ride, rows in x.loc[separate].groupby("ride_key"):
            wait.loc[rows.index] = model["rides"][ride].predict(inputs.loc[rows.index])
    return wait.round(1)


def clock(minute):
    return None if minute is None else f"{minute // 60:02d}:{minute % 60:02d}"


def forecast(day, arrival_times, ride_ids):
    hours = park_hours(day)
    start, end, label = hours
    flags = holidays.reindex([day.isoformat()]).iloc[0]
    results, ready = [], []
    for arrival in arrival_times:
        minute = int(arrival[:2]) * 60 + int(arrival[3:])
        for ride in ride_ids:
            status = entry_status(ride, day, minute, hours)
            if status == "Ready":
                ready.append((len(results), ride, minute))
            results.append({
                "ride_id": ride, "attraction": rides.at[ride, "official_name"],
                "arrival": arrival, "slot": clock(minute // 10 * 10),
                "status": status, "estimated_wait_minutes": None
            })

    if ready:
        rows = pd.DataFrame(ready, columns=["index", "ride_key", "minute"]).set_index("index")
        x = make_features(rows, day, start, end, flags)
        for index, estimate in predict_minutes(x, day, start).items():
            results[index]["estimated_wait_minutes"] = estimate

    return {
        "visit_date": day, "time_zone": "Europe/Berlin",
        "hours": label if start is not None else "Unavailable",
        "opens": clock(start), "minimum_close": clock(end),
        "missing_indicators": flags.index[flags.isna()].tolist(),
        "predictions": results
    }
