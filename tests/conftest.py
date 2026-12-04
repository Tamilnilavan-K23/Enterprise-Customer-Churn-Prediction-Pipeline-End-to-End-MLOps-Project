import os
import sys
from pathlib import Path

import mlflow
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# The inference module resolves model paths relative to the working directory.
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from src.app.main import app  # noqa: E402
from src.serving import inference  # noqa: E402

# The committed model that the dockerfile copies into the image.
DEPLOYED_ARTIFACTS = (
    PROJECT_ROOT / "src" / "serving" / "model"
    / "3b1a41221fc44548aed629fa42b762e0" / "artifacts"
)


@pytest.fixture(scope="session", autouse=True)
def deployed_model():
    """
    Pin the tests to the deployed model.

    Outside Docker, inference.py loads whichever model directory has the newest
    modification time (possibly a local mlruns/ run), which is not repeatable.
    """
    with pytest.MonkeyPatch.context() as mp:
        model_dir = str(DEPLOYED_ARTIFACTS / "model")
        feature_cols = (DEPLOYED_ARTIFACTS / "feature_columns.txt").read_text().splitlines()
        mp.setattr(inference, "MODEL_DIR", model_dir)
        mp.setattr(inference, "model", mlflow.pyfunc.load_model(model_dir))
        mp.setattr(inference, "FEATURE_COLS", [c.strip() for c in feature_cols if c.strip()])
        yield inference


@pytest.fixture(scope="session")
def client(deployed_model):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def valid_payload():
    """First row of data/raw/Telco-Customer-Churn.csv, limited to the API fields."""
    return {
        "gender": "Female",
        "Partner": "Yes",
        "Dependents": "No",
        "PhoneService": "No",
        "MultipleLines": "No phone service",
        "InternetService": "DSL",
        "OnlineSecurity": "No",
        "OnlineBackup": "Yes",
        "DeviceProtection": "No",
        "TechSupport": "No",
        "StreamingTV": "No",
        "StreamingMovies": "No",
        "Contract": "Month-to-month",
        "PaperlessBilling": "Yes",
        "PaymentMethod": "Electronic check",
        "tenure": 1,
        "MonthlyCharges": 29.85,
        "TotalCharges": 29.85,
    }
