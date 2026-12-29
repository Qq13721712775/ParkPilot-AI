"""Run against a local Uvicorn server with python test_api.py."""

import csv
import os
from pathlib import Path

import requests

URL = os.getenv("PARKPILOT_URL", "http://127.0.0.1:8001")
ROOT = Path(os.getenv("PARKPILOT_DATA", Path(__file__).resolve().parents[2] / "data"))
session = requests.Session()
session.trust_env = False


def predict(day, times, ids):
    payload = {"visit_date": day, "arrival_times": times, "ride_ids": ids}
    response = session.post(URL + "/predict", json=payload, timeout=20)
    response.raise_for_status()
    result = response.json()
    assert result["visit_date"] == day
    rows = result["predictions"]
    assert [(r["arrival"], r["ride_id"]) for r in rows] == [(t, i) for t in times for i in ids]
    for row in rows:
        wait = row["estimated_wait_minutes"]
        if row["status"] == "Ready":
            assert 0 <= wait <= 90
        else:
            assert wait is None
    return result


def statuses(day, times, ids):
    return [r["status"] for r in predict(day, times, ids)["predictions"]]


def check_examples():
    result = predict("2027-07-15", ["10:25", "11:37", "14:42"], [86, 70, 87])
    with (ROOT / "Tables/35_future_waits.csv").open(encoding="utf-8-sig") as f:
        for row, expected in zip(result["predictions"], csv.DictReader(f), strict=True):
            assert row["attraction"] == expected["Attraction"]
            assert row["arrival"] == expected["Arrival"]
            assert row["slot"] == expected["Slot"]
            assert row["estimated_wait_minutes"] == float(expected["Estimated wait (min)"])
    single = predict("2027-07-15", ["10:25"], [86])
    assert single["predictions"][0] == result["predictions"][0]


def check_calendar():
    water = [6, 30, 79]
    for day in ["2027-03-20", "2027-11-07", "2029-07-15"]:
        assert statuses(day, ["12:00"], water) == ["Ready"] * 3
    for day in ["2026-12-30", "2027-11-08", "2027-12-15", "2028-01-09", "2035-12-01"]:
        assert statuses(day, ["12:00"], water + [70]) == ["Outside water ride season"] * 3 + ["Ready"]
    assert statuses("2027-01-09", ["14:59", "15:00"], [25]) == [
        "Ready", "Check Euro-Mir farewell admission"]
    assert statuses("2027-03-20", ["12:00"], [25]) == ["Past last regular day"]
    for day, reason in [
        ("2026-12-24", "No regular day admission"), ("2027-01-10", "No regular day admission"),
        ("2027-03-06", "No regular day admission"), ("2027-03-07", "Check pre-opening admission"),
        ("2027-03-19", "Check pre-opening admission"), ("2027-12-25", "Check Christmas opening"),
        ("2028-02-29", "Check season dates"), ("2029-11-07", "Check season dates")
    ]:
        assert statuses(day, ["12:00"], [70]) == [reason]
    expected = ["Before opening", "Ready", "Ready", "Check extended hours"]
    assert statuses("2027-07-15", ["08:59", "09:00", "17:59", "18:00"], [70]) == expected
    assert statuses("2027-12-15", ["10:59", "11:00", "18:59", "19:00"], [70]) == expected


def check_future_batches(ids):
    times = [f"{minute // 60:02d}:{minute % 60:02d}" for minute in range(600, 960, 10)]
    for year, missing in [(2027, 0), (2028, 1), (2029, 1), (2035, 6)]:
        result = predict(f"{year}-07-15", times, ids)
        assert len(result["missing_indicators"]) == missing
        assert result["hours"] == ("Confirmed opening hours" if year == 2027 else "Estimated opening hours")
        rows = result["predictions"]
        assert len(rows) == 1260 and sum(r["status"] == "Ready" for r in rows) == 1224
        assert all(r["status"] == ("Past last regular day" if r["ride_id"] == 25 else "Ready") for r in rows)


def check_validation():
    sample = {"visit_date": "2027-07-15", "arrival_times": ["10:25"], "ride_ids": [86]}
    for changes in [
        {"visit_date": "2027-02-29"}, {"visit_date": "2023-12-31"}, {"visit_date": 1800000000},
        {"arrival_times": []}, {"arrival_times": ["24:00"]}, {"arrival_times": ["10:60"]},
        {"arrival_times": ["9:5"]}, {"ride_ids": []}, {"ride_ids": [999]}, {"ride_ids": [70, 70]},
        {"ride_ids": [True]}, {"ride_ids": ["86"]}, {"arrival_times": ["11:00"] * 145},
        {"wait": 5}
    ]:
        response = session.post(URL + "/predict", json=sample | changes, timeout=10)
        assert response.status_code == 422 and response.json()["detail"]


if __name__ == "__main__":
    home = session.get(URL + "/", timeout=10)
    assert home.json()["message"] == "Europa-Park Wait Time API is running", "Check the API port."
    info = session.get(URL + "/model-info", timeout=10).json()
    ids = [r["ride_id"] for r in session.get(URL + "/rides", timeout=10).json()]
    assert len(set(ids)) == info["attractions"] == 35
    check_examples()
    check_calendar()
    check_future_batches(ids)
    check_validation()
    print("Passed: notebook predictions, calendar rules, future batches and input validation.")
