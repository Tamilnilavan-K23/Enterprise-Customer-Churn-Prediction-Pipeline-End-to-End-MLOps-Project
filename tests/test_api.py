import json

import pandas as pd
import pytest

from src.data.preprocess import preprocess_data
from src.features.build_features import build_features

ALLOWED_LABELS = {"Likely to churn", "Not likely to churn"}

NUMERIC_FIELDS = ["tenure", "MonthlyCharges", "TotalCharges"]
CATEGORICAL_FIELDS = [
    "gender", "Partner", "Dependents", "PhoneService", "MultipleLines",
    "InternetService", "OnlineSecurity", "OnlineBackup", "DeviceProtection",
    "TechSupport", "StreamingTV", "StreamingMovies", "Contract",
    "PaperlessBilling", "PaymentMethod",
]


def assert_prediction(response):
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"prediction"}, body
    assert body["prediction"] in ALLOWED_LABELS


# --- Basic endpoints ---------------------------------------------------------

def test_root_redirects_to_ui(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/ui"


def test_root_returns_200_after_redirect(client):
    assert client.get("/").status_code == 200


def test_health_returns_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ui_is_reachable(client):
    response = client.get("/ui/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


# --- Valid predictions -------------------------------------------------------

def test_predict_valid_payload(client, valid_payload):
    assert_prediction(client.post("/predict", json=valid_payload))


def test_predict_low_risk_customer(client, valid_payload):
    valid_payload.update(
        Contract="Two year", tenure=72, PaperlessBilling="No",
        PaymentMethod="Credit card (automatic)", TotalCharges=2149.2,
    )
    assert_prediction(client.post("/predict", json=valid_payload))


# --- Request validation ------------------------------------------------------

@pytest.mark.parametrize("field", CATEGORICAL_FIELDS + NUMERIC_FIELDS)
def test_missing_required_field_returns_422(client, valid_payload, field):
    del valid_payload[field]
    response = client.post("/predict", json=valid_payload)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize("field, value", [
    ("tenure", "abc"),
    ("tenure", 1.5),
    ("MonthlyCharges", "abc"),
    ("TotalCharges", None),
    ("gender", 123),
    ("Contract", None),
    ("Partner", ["Yes"]),
])
def test_wrong_data_type_returns_422(client, valid_payload, field, value):
    valid_payload[field] = value
    assert client.post("/predict", json=valid_payload).status_code == 422


@pytest.mark.parametrize("kwargs", [
    {},
    {"json": {}},
    {"json": []},
    {"content": b"not json", "headers": {"content-type": "application/json"}},
], ids=["no-body", "empty-object", "array", "malformed-json"])
def test_empty_or_malformed_body_returns_422(client, kwargs):
    assert client.post("/predict", **kwargs).status_code == 422


@pytest.mark.parametrize("field", CATEGORICAL_FIELDS)
def test_unknown_category_returns_422(client, valid_payload, field):
    valid_payload[field] = "not-a-real-category"
    assert client.post("/predict", json=valid_payload).status_code == 422


# --- Numeric edge values -----------------------------------------------------

def test_zero_values_are_accepted(client, valid_payload):
    valid_payload.update(tenure=0, MonthlyCharges=0, TotalCharges=0)
    assert_prediction(client.post("/predict", json=valid_payload))


def test_very_large_values_are_accepted(client, valid_payload):
    valid_payload.update(tenure=1_000_000, MonthlyCharges=1e12, TotalCharges=1e15)
    assert_prediction(client.post("/predict", json=valid_payload))


@pytest.mark.parametrize("field", NUMERIC_FIELDS)
def test_negative_value_returns_422(client, valid_payload, field):
    valid_payload[field] = -1
    assert client.post("/predict", json=valid_payload).status_code == 422


@pytest.mark.parametrize("field", NUMERIC_FIELDS)
@pytest.mark.parametrize("literal", ["NaN", "Infinity"])
def test_non_finite_number_returns_422(client, valid_payload, field, literal):
    valid_payload[field] = "__VALUE__"
    body = json.dumps(valid_payload).replace('"__VALUE__"', literal)
    response = client.post(
        "/predict", content=body, headers={"content-type": "application/json"}
    )
    assert response.status_code == 422


# --- Failure handling --------------------------------------------------------

def test_model_failure_returns_server_error(client, valid_payload, deployed_model, monkeypatch):
    class BrokenModel:
        def predict(self, _):
            raise RuntimeError("secret internal detail")

    monkeypatch.setattr(deployed_model, "model", BrokenModel())
    response = client.post("/predict", json=valid_payload)
    assert response.status_code == 500
    assert "secret internal detail" not in response.text


# --- Training/serving consistency --------------------------------------------

def test_serving_features_match_training_features(deployed_model):
    """The same raw rows must encode identically in training and in serving."""
    raw = pd.read_csv("data/raw/Telco-Customer-Churn.csv")
    training = build_features(preprocess_data(raw.copy()), target_col="Churn")
    training = training[deployed_model.FEATURE_COLS].astype(float)

    mismatched = set()
    for i in range(50):
        row = raw.iloc[i].drop(["customerID", "Churn"]).to_dict()
        served = deployed_model._serve_transform(pd.DataFrame([row])).iloc[0].astype(float)
        mismatched.update(served.index[served.values != training.iloc[i].values])

    assert not mismatched, f"Features encoded differently in serving: {sorted(mismatched)}"


def test_api_passes_senior_citizen_to_model(client, valid_payload, deployed_model, monkeypatch):
    """SeniorCitizen is a model feature, so the API must not silently drop it."""
    seen = {}

    class RecordingModel:
        def predict(self, df):
            seen.update(df.iloc[0].to_dict())
            return [0]

    monkeypatch.setattr(deployed_model, "model", RecordingModel())
    valid_payload["SeniorCitizen"] = 1
    assert_prediction(client.post("/predict", json=valid_payload))
    assert seen["SeniorCitizen"] == 1
