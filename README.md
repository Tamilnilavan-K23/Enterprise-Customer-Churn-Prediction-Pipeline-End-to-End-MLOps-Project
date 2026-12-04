## Telco Churn – End-to-End ML Project

**[▶ Try the live demo](https://tamilnilavan-k23.github.io/Enterprise-Customer-Churn-Prediction-Pipeline-End-to-End-MLOps-Project/demo/)**: runs the trained model in your browser.

### Purpose

Build and ship a full machine-learning solution for predicting customer churn in a telecom setting—from data prep and modeling to an API + web UI deployed on AWS. The AWS service is not kept running, to avoid hosting costs; use the live demo above.

### Problem solved & benefits

- Faster decisions: Predicts which customers are likely to churn so teams can act before they leave.
- Operationalized ML: Model is accessible via a REST API and a simple UI; anyone can test it without notebooks.
- Repeatable delivery: CI/CD + containers mean every change can be rebuilt, tested, and redeployed in a consistent way.
- Traceable experiments: MLflow tracks runs, metrics, and artifacts for reproducibility and auditing.

### What I built

- Data & Modeling: Feature engineering + XGBoost classifier; experiments logged to MLflow.
- Model tracking: Runs, metrics, and the serialized model logged under a named MLflow experiment.
- Inference service: FastAPI app exposing /predict (POST) and a health check at /health; / redirects to the web UI.
- Web UI: Gradio interface mounted at /ui for quick, shareable manual testing.
- Containerization: Docker image with uvicorn entrypoint (src.app.main:app) listening on port 8000.
- CI/CD: GitHub Actions runs linting and tests, then builds the image and pushes it to Docker Hub.
- Orchestration: AWS ECS Fargate runs the container (serverless).
- Networking: Application Load Balancer (ALB) on HTTP:80 forwarding to a Target Group (IP targets on HTTP:8000).
- Security: Security groups scoped to allow ALB inbound 80 from the internet, and task inbound 8000 from the ALB SG.
- Observability: CloudWatch Logs for container stdout/stderr and ECS service events.

### Deployment flow (high-level)

- Push to main → GitHub Actions lints and tests the code, then builds the Docker image and pushes it to Docker Hub.
- ECS service is updated manually to force a new deployment; the workflow does not deploy to AWS.
- ALB health checks should use /health on port 8000; once healthy, traffic is routed to the new task.
- Users call POST /predict or open the Gradio UI at /ui via the ALB DNS.

### Roadblocks & how we solved them

Unhealthy targets behind ALB

- Cause: App didn’t respond at the health-check path; listener/target port mismatches.
- Fixes: Added a health endpoint (now GET /health); confirmed ALB listener on 80 forwards to TG on 8000. The TG health check path should be /health, because / now returns a redirect.

Module import error in container (ModuleNotFoundError: serving)

- Cause: Python path in the image didn’t include src/.
- Fixes: Set PYTHONPATH=/app/src in the Dockerfile; corrected uvicorn app path to src.app.main:app.

ALB DNS timing out

- Cause: Security group rules not aligned with traffic flow.
- Fixes: ALB SG allows inbound 80 from 0.0.0.0/0; task SG allows inbound 8000 from the ALB SG; outbound open.

ECS redeploy not picking up the new image

- Cause: Service still running previous task definition.
- Fixes: Force new deployment (CLI or console) after pushing the new image.

Gradio UI error (“No runs found in experiment”)

- Cause: Inference/UI expected an MLflow-logged model but couldn’t resolve a run.
- Fixes: Standardized MLflow experiment name and model logging in training; inference loads the logged model consistently (and a local path for dev).

Local testing vs. prod paths

- Cause: MLflow artifact URIs differ locally vs. in container.
- Fixes: For local dev, load via direct ./mlruns/.../artifacts/model; in prod, container loads the packaged model path used at build time.

### Testing

Run from the project root (Python 3.11):

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest -v
```

The suite has 64 test cases (all passing) in `tests/test_api.py`, run against the same committed model that the Docker image ships:

- Endpoints: `/` redirect, `/health`, `/ui`, and valid `/predict` requests.
- Request validation (422): missing fields, wrong types, empty or malformed bodies, unknown categories, negative numbers, NaN and Infinity.
- Edge values: zero and very large numbers.
- Failure handling: a model error returns HTTP 500 without leaking internal details.
- Training/serving consistency: 50 raw dataset rows must encode identically in both pipelines, and `SeniorCitizen` must reach the model.

GitHub Actions runs flake8 and the suite on pushes and pull requests to `main`/`master`; the Docker build and push job starts only if it passes.