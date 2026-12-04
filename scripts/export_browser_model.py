"""
Export the deployed XGBoost model to compact JSON for the browser demo (demo/).

Run from the project root after changing the deployed model:
    python scripts/export_browser_model.py
"""
import json
import math
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "src" / "serving" / "model" / "3b1a41221fc44548aed629fa42b762e0" / "artifacts"
OUTPUT = ROOT / "demo" / "model.json"


def main():
    model = joblib.load(ARTIFACTS / "model" / "model.pkl")
    learner = json.loads(model.get_booster().save_raw("json"))["learner"]
    features = (ARTIFACTS / "feature_columns.txt").read_text().splitlines()
    base_score = float(learner["learner_model_param"]["base_score"])

    trees = [
        {
            "feature": tree["split_indices"],
            "value": tree["split_conditions"],  # threshold, or leaf value on leaf nodes
            "left": tree["left_children"],      # -1 marks a leaf
            "right": tree["right_children"],
        }
        for tree in learner["gradient_booster"]["model"]["trees"]
    ]
    exported = {
        "features": [name.strip() for name in features if name.strip()],
        "base_margin": math.log(base_score / (1 - base_score)),
        "trees": trees,
    }

    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(exported, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {len(trees)} trees to {OUTPUT} ({OUTPUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
