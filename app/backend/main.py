"""FastAPI endpoints for the Europa-Park waiting time model."""

from datetime import date
from typing import Annotated

from fastapi import Body
from fastapi_offline import FastAPIOffline
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from prediction import forecast, model, rides

# FastAPI with a local copy of Swagger UI for classroom demonstrations.
app = FastAPIOffline(
    title="Europa-Park Wait Time API",
    description="Estimated posted waits for day visitors. All times use Europe/Berlin.",
    swagger_ui_parameters={"defaultModelsExpandDepth": -1, "validatorUrl": None},
)
Clock = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class Visit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visit_date: date = Field(ge=date(2024, 1, 1), description="Local date in YYYY-MM-DD format.")
    arrival_times: list[Clock] = Field(min_length=1, max_length=144)
    ride_ids: list[StrictInt] = Field(min_length=1, max_length=35, description="See GET /rides.")

    @field_validator("visit_date", mode="before")
    @classmethod
    def check_date(cls, value):
        if not isinstance(value, str) or len(value) != 10 or value[4] != "-" or value[7] != "-":
            raise ValueError("Use a local date in YYYY-MM-DD format.")
        return value

    @field_validator("ride_ids")
    @classmethod
    def check_rides(cls, ids):
        unknown = sorted(set(ids) - set(rides.index))
        if unknown:
            raise ValueError(f"Unknown ride IDs {unknown}. See GET /rides.")
        if len(ids) != len(set(ids)):
            raise ValueError("Use each ride ID once. For repeat visits, add arrival times.")
        return ids


class Prediction(BaseModel):
    ride_id: int
    attraction: str
    arrival: str
    slot: str
    status: str
    estimated_wait_minutes: float | None = Field(ge=0)


class VisitResult(BaseModel):
    visit_date: date
    time_zone: str
    hours: str
    opens: str | None
    minimum_close: str | None
    missing_indicators: list[str]
    predictions: list[Prediction]


@app.get("/")
def home():
    return {"message": "Europa-Park Wait Time API is running"}


@app.get("/model-info")
def model_info():
    return {
        "target": "Posted wait in minutes",
        "model": "Random forest with ride-specific models for selected attractions",
        "attractions": len(rides),
        "individual_models": len(model["rides"]),
        "training_rows": int(model["encoder"].named_transformers_["continuous"].n_samples_seen_),
        "fitted_until": model["fitted_until"],
        "slot_minutes": 10,
        "sklearn_version": model["sklearn_version"]
    }


@app.get("/rides")
def list_rides():
    return [{"ride_id": ride, "attraction": row.official_name, "area": row.area}
            for ride, row in rides.iterrows()]


examples = {
    "summer": {"summary": "Summer visit to Voltron Nevera and Silver Star",
               "value": {"visit_date": "2027-07-15", "arrival_times": ["10:25"], "ride_ids": [86, 70]}},
    "winter": {"summary": "Winter visit to Atlantica SuperSplash and Silver Star",
               "value": {"visit_date": "2027-12-15", "arrival_times": ["12:00"], "ride_ids": [6, 70]}},
    "later": {"summary": "Future visit with estimated hours",
              "value": {"visit_date": "2029-07-15", "arrival_times": ["11:37", "14:42"], "ride_ids": [87]}}
}


@app.post("/predict", response_model=VisitResult, summary="Predict waiting times", operation_id="predict")
def predict(visit: Annotated[Visit, Body(openapi_examples=examples)]):
    """Return one row for each arrival time and attraction, in input order.

    The slot is the start of the ten-minute interval. A null wait has a reason
    in status. Ready means the model can estimate a wait, without a live status check.
    """
    return forecast(visit.visit_date, visit.arrival_times, visit.ride_ids)
