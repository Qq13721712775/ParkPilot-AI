# Europa-Park Wait Time API

The API estimates the posted queue time at arrival. It runs locally without a live queue feed.

## Run

Use Python 3.12 in a virtual environment. From the backend directory run

```sh
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8001
```

The default layout uses the notebook's existing files.

```text
data/
    EuropaPark_Data.zip
    Models/EuropaPark_wait.joblib
    Tables/35_future_waits.csv
app/
    backend/
        main.py
        prediction.py
        test_api.py
        requirements.txt
```

Set PARKPILOT_DATA to the absolute path of the data folder if the layout changes. The service reads only Attractions.csv, Calendar.csv and Regional_holidays.csv from the archive. The test client also reads Table 35. Use the model from the project with the scikit-learn version pinned in requirements.txt.

Open [Swagger UI](http://127.0.0.1:8001/docs#/default/predict). Choose a request from the examples, select **Try it out** and then **Execute**. Swagger UI loads from the installed package.

| Endpoint | Purpose |
| --- | --- |
| GET / | Check the service |
| GET /model-info | Read the training cutoff, sample count and model details |
| GET /rides | Look up the 35 attraction IDs, names and areas |
| POST /predict | Estimate waits for every combination of local arrival time and ride |

## Sample request and response

The following request was sent to POST /predict on the local server.

```json
{"visit_date": "2027-07-15", "arrival_times": ["10:25"], "ride_ids": [86, 70]}
```

HTTP 200

```json
{
  "visit_date": "2027-07-15",
  "time_zone": "Europe/Berlin",
  "hours": "Confirmed opening hours",
  "opens": "09:00",
  "minimum_close": "18:00",
  "missing_indicators": [],
  "predictions": [
    {
      "ride_id": 86,
      "attraction": "Voltron Nevera powered by Rimac",
      "arrival": "10:25",
      "slot": "10:20",
      "status": "Ready",
      "estimated_wait_minutes": 52.6
    },
    {
      "ride_id": 70,
      "attraction": "Silver Star",
      "arrival": "10:25",
      "slot": "10:20",
      "status": "Ready",
      "estimated_wait_minutes": 35.4
    }
  ]
}
```

## Interpreting the results

- Enter one date in YYYY-MM-DD format from 2024 onwards, 1–144 local arrival times in HH:MM format and 1–35 distinct ride IDs. For one ride, use a list with one ID. Rows follow time order as supplied, then the order of ride IDs.
- An arrival at 10:25 uses the slot starting at 10:20. The prediction is in minutes. A status of Ready means the input supports a forecast. Actual ride operation, boarding eligibility and the visitor's own wait can differ.
- Confirmed hours refer to the published season in the stored calendar. Estimated hours use the usual pattern for later years. Minimum close is the end of the supported forecast window. Some dates need a schedule check.
- Missing holiday indicators appear in the response. The fitted model uses training averages for missing flags. More distant dates have less calendar information.
- A null estimate indicates that the ride or time cannot be scheduled from the available information. Use the returned reason. Never treat null as a zero-minute wait.
- Invalid dates, clock values and ride IDs return HTTP 422. A valid winter request can return HTTP 200 with a mix of estimates and seasonal exclusions.

## Tests

With the service running, open a second terminal in this directory and run `python test_api.py`. To test a different server address set PARKPILOT_URL first. The client checks the model metadata, all 35 IDs, the nine notebook predictions, winter exclusions, the Euro-Mir cutoff, park hours, distant years and input validation.
