"""Project backlog: simulated work for an energy company's forecasting team.

The tasks read like tickets from a real team: each has a stakeholder, a reason
and acceptance criteria. This file is the single source; it can
  - write docs/BACKLOG.md                 uv run python scripts/backlog.py md
  - create GitHub milestones, labels and issues (needs the gh CLI, logged in)
                                          uv run python scripts/backlog.py issues --dry-run
                                          uv run python scripts/backlog.py issues
  - also put them on a GitHub Projects board (Todo / In Progress / Done)
                                          gh auth refresh -s project   (once)
                                          uv run python scripts/backlog.py issues --project
Re-running skips issues and board items that already exist.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCENARIO = """\
You are the ML platform engineer in the forecasting team of a mid-size German energy
company. Three internal customers depend on you:

- **Trading desk**: bids on the day-ahead market; gate closure is 12:00 CET, so a
  price forecast for tomorrow must be ready by 11:00 CET every day.
- **Grid operations**: plans for tomorrow's load (Netzlast) and renewable feed-in.
- **Risk & compliance**: needs every production model documented, reproducible and
  monitored (model risk management, audit).

Data comes from SMARD (Bundesnetzagentur). Everything runs on the Mac Studio lab:
kind + Kubeflow, MLflow, and the local LLM gateway.
"""

MILESTONES = [
    ("M1 Data foundation", "Reliable bronze, silver and gold data for prices, load and renewables"),
    ("M2 Forecasting models", "Baselines, then price and load forecasts that beat them"),
    ("M3 MLOps pipeline", "Kubeflow pipeline, MLflow tracking and registry, serving"),
    ("M4 Operations", "Monitoring, SLOs, incidents and reporting, as if in production"),
    ("M5 LLM layer", "MCP tools and an analyst assistant on top of the data, with evaluation"),
    ("M6 AWS and Bedrock", "Run the same model and gateway on AWS, the cloud most banks and fintechs ask for"),
]

LABELS = {
    "data": "1d76db", "model": "5319e7", "mlops": "0e8a16", "ops": "d93f0b",
    "llm": "fbca04", "docs": "c5def5", "aws": "ff9900", "security": "b60205",
    "stakeholder:trading": "bfd4f2", "stakeholder:grid-ops": "bfd4f2",
    "stakeholder:risk": "bfd4f2", "stakeholder:platform": "bfd4f2",
}

# (milestone index, title, labels, story, acceptance criteria)
TASKS = [
    # M1 Data foundation
    (0, "Backfill day-ahead prices from 2019", ["data", "stakeholder:trading"],
     "Trading wants several years of history to see seasonality and the 2022 price crisis.",
     ["`ingest_smard.py 2019-01-01` downloads all weekly chunks into bronze",
      "`build_silver.py` writes one Parquet partition per year, 2019 to today",
      "Quality report shows rows, missing hours and negative-price hours per year"]),
    (0, "Ingest load and renewable generation series", ["data", "stakeholder:grid-ops"],
     "Grid operations needs load (Netzlast), wind and solar feed-in next to prices.",
     ["Ingest script takes a SMARD filter id as a parameter (price 4169, plus load, "
      "wind onshore, wind offshore and solar: look the ids up on smard.de and note them in the README)",
      "Each series lands in its own bronze folder and silver table",
      "Lake README lists each dataset with source, filter id, start date and licence"]),
    (0, "Ingest ENTSO-E day-ahead forecasts and cross-border flows", ["data", "stakeholder:trading", "stakeholder:grid-ops"],
     "Trading wants what the market saw before the auction: the official load and wind/solar forecasts, and power flows with the neighbours.",
     ["Pull from the ENTSO-E Transparency Platform API (free account; the security token lives in .env, never in Git)",
      "Series for the DE-LU bidding zone: day-ahead load forecast, wind and solar forecast, cross-border physical flows and scheduled exchanges with FR, NL, AT, CH, PL, CZ, DK",
      "Same bronze/silver layout as SMARD; a check that ENTSO-E and SMARD actuals agree within a set tolerance",
      "Note which series are published before the 12:00 auction and so can be used as features"]),
    (0, "Ingest French generation and load from RTE eCO2mix", ["data", "stakeholder:trading"],
     "French nuclear availability and French demand move German prices through interconnectors; Trading wants them in the model.",
     ["Download eCO2mix national data (load, nuclear, hydro, wind, solar, exchanges) from RTE / the ODRE open-data portal",
      "Quarter-hour data aligned to UTC and the same silver schema as SMARD",
      "Notebook: German day-ahead price against French nuclear output and the DE-FR exchange, with a short note on what it shows",
      "A French glossary in the README (consommation, production nucléaire, échanges transfrontaliers, prévision J-1)"]),
    (0, "Ingest weather forecasts as covariates", ["data", "model", "stakeholder:trading", "stakeholder:grid-ops"],
     "Wind and solar output, and so prices, follow the weather; the model needs the weather forecast that was known before the auction.",
     ["Hourly forecasts of wind speed (100 m), solar radiation and temperature for a handful of German locations, from Open-Meteo (historical forecast API) or DWD open data",
      "Stored with the time the forecast was issued, so the backtest only uses forecasts available before the 12:00 deadline",
      "Handles gaps and stale feeds: a missing run falls back to the previous run and is flagged, never silently filled",
      "Note on the data licence and attribution (DWD / Open-Meteo terms)"]),
    (0, "Data quality checks on silver", ["data", "stakeholder:risk"],
     "Risk asks how we know the data is complete before a model uses it.",
     ["Checks for missing hours, duplicate timestamps, DST days with 23/25 hours, "
      "values outside a plausible range",
      "Checks run as part of build_silver and fail loudly",
      "Results written to a small JSON report per run"]),
    (0, "Gold feature table", ["data", "model"],
     "Models need one table with the target and its features, built the same way every time.",
     ["Features: price lags 24h and 168h, hour, weekday, German public holidays, "
      "load, renewables share of load, ENTSO-E day-ahead wind/solar/load forecasts, French nuclear output, net imports, weather forecasts (wind, radiation, temperature)",
      "Written to gold as Parquet with a feature list in the README",
      "No feature uses information that was not available at 11:00 CET the day before (no leakage)"]),
    (0, "Stream new SMARD values through Kafka", ["data", "ops", "stakeholder:trading", "stakeholder:platform"],
     "Trading wants new actuals and forecasts as soon as they are published, not once a day; Platform wants to see streaming before committing to it.",
     ["Kafka-compatible broker on kind (Redpanda or Strimzi), with one topic per series",
      "Producer replays SMARD updates at quarter-hour granularity; a consumer writes to silver",
      "Schema in a registry (JSON Schema or Avro); a bad message goes to a dead-letter topic",
      "Lag and throughput visible in Grafana; a short note on when batch is good enough and streaming is not"]),
    # M2 Forecasting models
    (1, "Baselines for the day-ahead price", ["model", "stakeholder:trading"],
     "Before any model, Trading wants to know what 'yesterday's price' already achieves.",
     ["Naive baselines: same hour yesterday (lag 24) and same hour last week (lag 168)",
      "Time-based split: train up to a cut-off date, test on the months after it",
      "MAE and RMSE in EUR/MWh per baseline in notebook 02"]),
    (1, "Gradient-boosting price forecast", ["model", "stakeholder:trading"],
     "Trading needs a forecast that is clearly better than the baselines.",
     ["HistGradientBoostingRegressor on the gold features",
      "Rolling-origin backtest over at least 6 months",
      "Beats the best baseline on MAE; result and caveats written up in the notebook"]),
    (1, "Load (Netzlast) forecast for tomorrow", ["model", "stakeholder:grid-ops"],
     "Grid operations plans with tomorrow's load: a classic utility demand forecast.",
     ["Same approach as the price model: baselines first, then a model",
      "MAE in MW and as a percentage (MAPE) per hour of day",
      "Note where the error is largest (holidays, DST, heat waves)"]),
    (1, "Negative-price risk as a classification problem", ["model", "stakeholder:trading", "stakeholder:risk"],
     "Trading asks: what is the probability that tomorrow's price goes below zero in a given hour?",
     ["Frame as binary classification; explain why not regression (Designing ML Systems, ch. 2)",
      "Handle class imbalance; report precision, recall and a calibration plot",
      "One paragraph for a non-technical reader on how to use the probability"]),
    (1, "Prediction intervals", ["model", "stakeholder:risk"],
     "Risk wants a range, not just a point: how wrong could tomorrow's forecast be?",
     ["Quantile regression (10% and 90%) for the price model",
      "Coverage check: the 80% interval contains about 80% of actual prices in the test period",
      "Score the intervals with pinball (quantile) loss, the metric traders and forecast providers use"]),
    (1, "Conformal calibration of the forecast bands", ["model", "stakeholder:risk", "stakeholder:trading"],
     "An optimiser or trader can only rely on the 80% band if it really holds about 80% of outcomes, also in new months.",
     ["Split conformal prediction on a calibration window to adjust the quantile bands (e.g. MAPIE or a short hand-written version)",
      "Coverage before and after calibration, per hour of day and for negative-price hours",
      "Rolling recalibration in the backtest, so coverage holds as the market changes",
      "One paragraph in plain words: what calibrated means and why it matters to the optimiser"]),
    (1, "Point-in-time correct features", ["model", "data", "stakeholder:trading", "stakeholder:risk"],
     "Risk asks: could the backtest have used data that was not yet known when the forecast was made?",
     ["Every feature row carries an 'as of' timestamp: only values published before the forecast deadline are used",
      "One deliberate leak (e.g. a daily average that includes later hours) shown with its effect on backtest error",
      "A test that fails if any feature timestamp is later than the forecast time"]),
    # M3 MLOps pipeline
    (2, "Kubeflow pipeline: ingest to evaluation", ["mlops", "stakeholder:platform"],
     "The notebook steps must run as a repeatable pipeline, not by hand.",
     ["KFP v2 pipeline with components: ingest, silver, gold, train, evaluate",
      "Runs on the kind cluster; parameters for date range and model settings",
      "Pipeline definition and how to run it in the README"]),
    (2, "MLflow tracking and model registry", ["mlops", "stakeholder:risk"],
     "Risk needs to know which data and parameters produced the model in production.",
     ["Each training run logs parameters, metrics, data version and the model to MLflow",
      "Models move through registry stages; only a registered model can be served",
      "A run can be reproduced from its MLflow record"]),
    (2, "Feature store and data versioning with Feast and DVC", ["mlops", "data", "stakeholder:risk", "stakeholder:platform"],
     "Risk asks: which exact data and features trained the model in production, and are training and serving features the same?",
     ["Feast feature definitions for the gold table (price lags, rolling stats, calendar, renewables share)",
      "Offline store for training, online store (Redis) for the daily forecast; one definition for both",
      "DVC (or Delta/lakeFS) versions the gold data; the data version is logged with each MLflow run",
      "A test fails if training and serving features differ (training/serving skew)"]),
    (2, "Daily scheduled run before gate closure", ["mlops", "stakeholder:trading"],
     "The forecast must be ready every day by 11:00 CET without anyone pressing a button.",
     ["Recurring pipeline run each morning (Kubeflow recurring run)",
      "Writes tomorrow's 24 hourly forecasts to gold with a run id",
      "Weekly retraining as a separate schedule"]),
    (2, "Serve the price model with KServe", ["mlops", "stakeholder:platform"],
     "Other teams want to call the model over an API instead of reading files.",
     ["InferenceService on kind serving the registered model",
      "Example request and response in the README",
      "Canary rollout of a new model version with a traffic split"]),
    (2, "Model releases as pull requests (GitOps with Argo CD)", ["mlops", "stakeholder:platform", "stakeholder:risk"],
     "Risk asks: who approved the model now in production, and how do we go back? Platform wants no manual kubectl.",
     ["KServe InferenceService and gateway manifests live in Git (Helm or Kustomize); Argo CD syncs them to kind",
      "Registering a new model version in MLflow opens a PR that bumps the version in the manifest",
      "Merge deploys it; rollback is a Git revert, demonstrated once and timed",
      "Commit history gives an audit trail: model version, reviewer, date (see ADR 0003)"]),
    (2, "Canary release with an automatic evaluation gate", ["mlops", "ops", "stakeholder:trading", "stakeholder:platform"],
     "Trading accepts a new model only if it is at least as good as the current one on live traffic.",
     ["Argo Rollouts (or KServe canary) sends 10% of requests to the new model version",
      "Analysis step checks forecast error against the current model and p95 latency against the SLO",
      "Promotes automatically when both pass, rolls back automatically when either fails",
      "One forced failure (a deliberately worse model) is rolled back and written up"]),
    (2, "Model card for the price model", ["docs", "stakeholder:risk"],
     "Model risk management requires documentation before go-live.",
     ["Model card: purpose, data, features, training period, metrics, known limits, owner",
      "Lists what the model must not be used for",
      "Stored in docs/ and linked from the MLflow model version"]),
    (2, "Secure supply chain for the serving image", ["mlops", "security", "stakeholder:platform", "stakeholder:risk"],
     "Risk wants to know exactly what runs in production and that nobody swapped it on the way.",
     ["Container image scanned with Trivy in CI; build fails on critical CVEs",
      "SBOM generated for the image and stored with the model version in MLflow",
      "Image signed with cosign; the cluster only runs signed images (policy in kind)",
      "Dependencies pinned (uv.lock) and updated by Dependabot or Renovate"]),
    # M4 Operations
    (3, "Serverless GCP deployment of the daily forecast (Terraform)", ["ops", "infra", "finops", "stakeholder:platform"],
     "The public forecast needs a host that is always on and costs almost nothing: see ADR 0004.",
     ["Terraform for: Artifact Registry, Cloud Run job, Cloud Scheduler (about 08:30 Europe/Berlin, one retry), Cloud Storage buckets, Secret Manager, service accounts with least privilege",
      "GitHub Actions builds the container and applies Terraform through Workload Identity Federation; no service-account keys anywhere",
      "Cloud Monitoring alerts: job failed, and forecast JSON not updated by 10:00",
      "Billing budget with alerts at EUR 5 and EUR 10, created before anything else; actual monthly cost recorded in the README",
      "The same container image runs locally (kind) and on Cloud Run"]),
    (3, "Public daily forecast service with an incident log", ["ops", "stakeholder:trading", "stakeholder:platform"],
     "Production means other people rely on the forecast: publish it every day, in the open, and run it like a service for 6 months.",
     ["A small public page and a JSON API with tomorrow's day-ahead price forecast and its 80% band, updated by 10:00 Europe/Berlin",
      "Public accuracy history: forecast vs actual, MAE and pinball loss per week, on-time rate against the 99% SLO",
      "docs/incidents.md: one entry per incident (date, impact, cause, fix, follow-up), written within a day",
      "Runs for at least 6 months; a short monthly note on LinkedIn with the numbers and one lesson",
      "Attribution for SMARD, ENTSO-E and weather data on the page; no secrets or personal data in the public repo"]),
    (3, "Daily forecast delivered before the day-ahead deadline", ["ops", "stakeholder:trading", "stakeholder:platform"],
     "Trading needs tomorrow's forecast before the day-ahead auction; a late forecast is worth nothing.",
     ["Scheduled run produces tomorrow's 96 quarter-hour price forecasts (with intervals) by 10:00 Europe/Berlin every day",
      "On-time rate tracked as an SLO (target 99%) with an alert when the forecast is late or missing",
      "Fallback: if training or data ingestion fails, publish the last good model's forecast (or the lag-168 baseline) and flag it",
      "Each published forecast stored with its model version, so live error can be compared with the backtest later"]),
    (3, "Forecast monitoring and drift", ["ops", "stakeholder:trading"],
     "Trading needs to know when the forecast gets worse, before it costs money.",
     ["Daily job compares yesterday's forecast with actual prices (MAE per day)",
      "Data drift report on the input features (Evidently or similar)",
      "Dashboard with error and drift over time (Grafana)"]),
    (3, "SLO: forecast available by 11:00 CET", ["ops", "stakeholder:trading", "stakeholder:platform"],
     "Make the trading desk's requirement measurable.",
     ["SLI defined (forecast for all 24 hours present by 11:00 CET), SLO target e.g. 99% of days",
      "Alert when the run has not finished by 10:30 CET",
      "Monthly SLO report"]),
    (3, "Game day: SMARD API outage", ["ops", "stakeholder:platform"],
     "What happens when the data source is down on a trading morning?",
     ["Simulate: block the SMARD API during the morning run",
      "Defined fallback (e.g. publish the lag-168 baseline, flagged as fallback)",
      "Runbook and a short incident write-up (timeline, impact, fix, follow-ups)"]),
    (3, "Monthly accuracy report for risk", ["ops", "docs", "stakeholder:risk"],
     "Risk & compliance reviews model performance monthly.",
     ["Generated report: accuracy vs baselines, interval coverage, incidents, model versions used",
      "Written for a non-technical reader; numbers reproducible from MLflow"]),
    (3, "Secrets and least-privilege access", ["ops", "security", "stakeholder:platform", "stakeholder:risk"],
     "An audit finding at most banks: secrets in Git and service accounts that can do everything.",
     ["gitleaks as a pre-commit hook and in CI; the repo history is clean",
      "All secrets (.env, LiteLLM master key, Langfuse keys) outside Git, loaded from the environment or a secret store",
      "Kubernetes: one service account per component with minimal RBAC; NetworkPolicies so only the gateway reaches the models",
      "Short write-up: who can access what, and how a key is rotated"]),
    # M5 LLM layer
    (4, "MCP server exposing SMARD data as tools", ["llm", "stakeholder:platform"],
     "Analysts want to ask questions about prices in plain language; agents need tools, not files.",
     ["MCP server with tools such as get_prices(date range), get_forecast(date), daily_summary(date)",
      "Reachable through the local LLM gateway",
      "README shows a client calling the tools"]),
    (4, "Analyst assistant: explain yesterday's prices", ["llm", "stakeholder:trading"],
     "Trading's morning question: why was yesterday expensive (or negative)?",
     ["Assistant uses the MCP tools (prices, load, renewables share) to answer",
      "Answers cite the numbers it used; no invented figures",
      "Routed through the gateway; small vs large model compared"]),
    (4, "Tracing and cost per call with Langfuse", ["llm", "ops", "stakeholder:platform", "stakeholder:risk"],
     "Platform and Risk want to see every LLM call: who asked, which model answered, how long it took and what it cost.",
     ["Langfuse self-hosted with Docker Compose, bound to 127.0.0.1; keys in .env, never in Git",
      "LiteLLM gateway sends every call to Langfuse (litellm_settings: success_callback)",
      "Traces show model alias, latency, tokens and cost; virtual key or user as a tag",
      "Dashboard compares small vs large: latency, tokens and cost per 1,000 calls (a LinkedIn post)"]),
    (4, "Evaluation set for the assistant", ["llm", "stakeholder:risk"],
     "Before anyone relies on the assistant, measure how often it is right.",
     ["20 to 30 questions with expected answers from the data, stored as a Langfuse dataset",
      "Automatic checks for numbers; manual review for explanations",
      "Results per model and prompt version, kept in the repo"]),
    (4, "Threat model for the LLM layer", ["llm", "security", "docs", "stakeholder:risk", "stakeholder:platform"],
     "Before analysts rely on the assistant, Security wants the risks named and owned.",
     ["Threat model of gateway, MCP tools and assistant against the OWASP Top 10 for LLM applications",
      "Each risk with a control (existing or planned) and an owner",
      "Data flow diagram: which data may reach which model (local vs cloud)",
      "Stored in docs/security/threat-model.md"]),
    (4, "Guardrails on the LLM gateway", ["llm", "security", "stakeholder:risk", "stakeholder:platform"],
     "Risk asks: what stops personal data leaking to a model, or a prompt hijacking the assistant's tools?",
     ["PII detection on requests (e.g. Presidio) with masking or blocking, configured in the LiteLLM gateway",
      "Prompt-injection check before tool calls; MCP tools are read-only and allow-listed",
      "Per-key limits: allowed models, rate limits and budgets (virtual keys)",
      "Every block or mask logged and visible in Langfuse; a LinkedIn post with before/after examples"]),
    (4, "AI governance file: EU AI Act and DORA", ["docs", "security", "stakeholder:risk"],
     "A regulator or auditor asks how the bank governs this AI system.",
     ["Risk classification of the forecast model and the assistant under the EU AI Act, with reasoning",
      "Mapping to DORA: ICT risk, incident handling (game day), third-party risk (OpenAI/Bedrock)",
      "Links to model card, threat model, evaluation results and monitoring as evidence",
      "One page a compliance officer can read"]),
    (4, "Prompts, routing and guardrails as versioned config (GitOps for the LLM layer)", ["llm", "mlops", "security", "stakeholder:platform", "stakeholder:risk"],
     "Risk wants every change to a prompt, model route or guardrail reviewed and reversible, like code.",
     ["LiteLLM model list, router rules, guardrail settings and system prompts live in Git, deployed by Argo CD",
      "CI runs the evaluation set on every PR; merge is blocked if quality, cost per successful task or guardrail tests regress",
      "Each deployed config carries a version that Langfuse traces record, so answers can be traced to a config",
      "Rollback of a bad prompt change shown end to end"]),
    # M6 AWS and Bedrock
    (5, "AWS account with guardrails", ["aws", "stakeholder:risk", "stakeholder:platform"],
     "Before any experiment, Risk wants to know that cost and access are under control.",
     ["Root account locked away; daily work through IAM Identity Center with MFA",
      "Budget alarm (e.g. EUR 20 a month) with email alerts",
      "One region for everything (eu-central-1, Frankfurt) for data residency",
      "Setup steps written down in docs/aws.md"]),
    (5, "Terraform for the AWS baseline", ["aws", "mlops", "stakeholder:platform"],
     "Platform wants every cloud resource in code, so it can be reviewed and torn down.",
     ["Terraform for an S3 bucket (gold data, model artifacts) and the IAM roles SageMaker and Bedrock need",
      "Remote state with locking; terraform destroy removes everything",
      "Least-privilege IAM: no wildcard actions on production resources"]),
    (5, "Train and register the price model on SageMaker", ["aws", "mlops", "stakeholder:trading"],
     "Trading's model should run the same way on AWS as on the Mac Studio lab.",
     ["SageMaker training job with the scikit-learn container, reading gold data from S3",
      "Model registered in the SageMaker Model Registry with its metrics",
      "Comparison with the local run: MAE, run time and cost"]),
    (5, "Daily forecast on SageMaker", ["aws", "mlops", "stakeholder:trading"],
     "The day-ahead forecast is needed once a day, so a batch job fits better than an always-on endpoint.",
     ["Batch transform (or a serverless endpoint) producing tomorrow's 24 hourly forecasts",
      "Cost per day written down; resources torn down after the test",
      "Notes on when a real-time endpoint would be worth its cost"]),
    (5, "Bedrock behind the LLM gateway", ["aws", "llm", "stakeholder:platform", "stakeholder:risk"],
     "Teams want a cloud model as a third option next to small and large, without changing their code.",
     ["A cloud alias in gateway/litellm.yaml pointing at a Bedrock model in eu-central-1",
      "Routing rule: anything marked sensitive never leaves the local models",
      "bench_llm.py run against small, large and cloud: accuracy, latency and cost per 1,000 tokens"]),
    (5, "RAG over market reports with Bedrock Knowledge Bases", ["aws", "llm", "stakeholder:trading", "stakeholder:risk"],
     "Analysts want answers grounded in documents (TSO reports, regulator notices), not just in the price data.",
     ["A small document set in S3 (public reports from SMARD, ENTSO-E, the Bundesnetzagentur)",
      "Bedrock Knowledge Base with a vector store; local alternative with pgvector next to the gateway for comparison",
      "Retrieval quality checked with 15 questions whose answers are in the documents; answers cite their source",
      "Cost per 1,000 questions and per GB indexed written down; everything torn down after the test"]),
    (5, "First GPU job: serve an open model with vLLM", ["aws", "llm", "ops", "stakeholder:platform"],
     "Platform wants to know what a self-hosted model costs per hour and per 1,000 requests compared with Bedrock.",
     ["One rented cloud GPU (e.g. g5/g6 on AWS or an L4 on GCP), started from Terraform, shut down automatically after 2 hours",
      "vLLM serving the same open model as the local large alias; added to the gateway as a fourth alias",
      "Load test: throughput, time to first token, GPU utilisation and memory",
      "Cost per hour and per 1,000 requests vs Bedrock vs the Mac Studio, in a short write-up"]),
    (5, "Analyst assistant as a Bedrock agent", ["aws", "llm", "stakeholder:trading"],
     "Compare a managed agent service with the self-built assistant from M5.",
     ["The assistant from M5 rebuilt with Bedrock agents (or AgentCore), using the same tools",
      "Same evaluation set as M5; results side by side",
      "Write-up: what the managed service saves and what it costs (money, lock-in, control)"]),
    (5, "AWS cost report", ["aws", "docs", "stakeholder:risk"],
     "\"What it cost\" belongs in every write-up (a Klarna ad asked for exactly that on CVs).",
     ["Cost per experiment from Cost Explorer, by service",
      "Local vs AWS comparison for the same workloads",
      "One paragraph a non-technical reader can follow"]),
]


# Tasks already done before the issues were created: created, then closed with this note.
DONE = {
    "Ingest load and renewable generation series":
        "Done: wind, solar, load and residual load forecasts ingested into bronze and silver (commit 3140196).",
    "Gold feature table":
        "Done: build_gold.py with price lags, rolling stats, calendar and holiday features (commit 65bf1a2).",
    "Baselines for the day-ahead price":
        "Done: train_baseline.py with naive_24h and naive_168h on a time-based split (commit bd357c0).",
}

# Started but not finished: a comment is added to the open issue.
PROGRESS = {
    "Gradient-boosting price forecast":
        "First version in train_baseline.py (commit bd357c0), but naive_24h still beats it on MAE. "
        "Next: rolling-origin backtest, check features for staleness, tune.",
}


def issue_body(story: str, criteria: list[str]) -> str:
    checks = "\n".join(f"- [ ] {c}" for c in criteria)
    return f"{story}\n\n**Acceptance criteria**\n\n{checks}\n\n_Part of the simulated backlog; see docs/BACKLOG.md._"


def write_markdown() -> Path:
    lines = ["# Backlog", "", "Generated from `scripts/backlog.py`; edit there, then run "
             "`uv run python scripts/backlog.py md`.", "", "## Scenario", "", SCENARIO]
    for m, (name, goal) in enumerate(MILESTONES):
        lines += [f"## {name}", "", goal, ""]
        for mi, title, labels, story, criteria in TASKS:
            if mi != m:
                continue
            stakeholders = ", ".join(l.split(":")[1] for l in labels if l.startswith("stakeholder:"))
            done = title in DONE
            lines += [f"### {title}{' (done)' if done else ''}", "", f"*{stakeholders or 'team'}*: {story}", ""]
            lines += [f"- [{'x' if done else ' '}] {c}" for c in criteria] + [""]
            note = DONE.get(title) or PROGRESS.get(title)
            if note:
                lines += [f"> {note}", ""]
    out = ROOT / "docs" / "BACKLOG.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines))
    return out


def gh(*args: str, dry: bool = False) -> str:
    if dry:
        print("gh", " ".join(args))
        return ""
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def create_issues(dry: bool) -> list[str]:
    for name, color in LABELS.items():
        gh("label", "create", name, "--color", color, "--force", dry=dry)

    existing_ms = [] if dry else [m["title"] for m in json.loads(gh("api", "repos/{owner}/{repo}/milestones?state=all"))]
    for name, goal in MILESTONES:
        if name not in existing_ms:
            gh("api", "repos/{owner}/{repo}/milestones", "-f", f"title={name}", "-f", f"description={goal}", dry=dry)

    existing = {} if dry else {i["title"]: i["url"] for i in json.loads(
        gh("issue", "list", "--state", "all", "--limit", "500", "--json", "title,url"))}
    urls = list(existing.values())
    created = 0
    for mi, title, labels, story, criteria in TASKS:
        if title in existing:
            continue
        args = ["issue", "create", "--title", title, "--body", issue_body(story, criteria),
                "--milestone", MILESTONES[mi][0]]
        for label in labels:
            args += ["--label", label]
        url = gh(*args, dry=dry).strip()
        if url:
            urls.append(url)
        if title in DONE:
            gh("issue", "close", url or "<new issue>", "--comment", DONE[title], dry=dry)
        elif title in PROGRESS:
            gh("issue", "comment", url or "<new issue>", "--body", PROGRESS[title], dry=dry)
        created += 1
    print(f"{'would create' if dry else 'created'} {created} issues, "
          f"{len(TASKS) - created} already existed")
    return urls


PROJECT_TITLE = "power-mlops backlog"


def add_to_project(urls: list[str], dry: bool) -> None:
    """Create (or reuse) a user-level GitHub Project, link it to the repo, add every issue."""
    if dry:
        print(f"gh project create --owner @me --title '{PROJECT_TITLE}'  (unless it exists)")
        print("gh project link <number> --owner @me --repo <this repo>")
        print("gh project item-add <number> --owner @me --url <issue url>  (each issue)")
        return
    projects = json.loads(gh("project", "list", "--owner", "@me", "--format", "json"))["projects"]
    match = [p for p in projects if p["title"] == PROJECT_TITLE]
    if match:
        number = match[0]["number"]
    else:
        number = json.loads(gh("project", "create", "--owner", "@me", "--title", PROJECT_TITLE,
                               "--format", "json"))["number"]
    repo = json.loads(gh("repo", "view", "--json", "nameWithOwner"))["nameWithOwner"]
    subprocess.run(["gh", "project", "link", str(number), "--owner", "@me", "--repo", repo],
                   capture_output=True)  # fine if already linked
    items = json.loads(gh("project", "item-list", str(number), "--owner", "@me",
                          "--limit", "500", "--format", "json"))["items"]
    on_board = {i.get("content", {}).get("url") for i in items}
    added = 0
    for url in urls:
        if url not in on_board:
            gh("project", "item-add", str(number), "--owner", "@me", "--url", url)
            added += 1
    print(f"project '{PROJECT_TITLE}' (#{number}): added {added} issues")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "md"
    if cmd == "md":
        print(f"wrote {write_markdown()}")
    elif cmd == "issues":
        dry = "--dry-run" in sys.argv
        urls = create_issues(dry)
        if "--project" in sys.argv:
            add_to_project(urls, dry)
    else:
        sys.exit("usage: backlog.py md | issues [--project] [--dry-run]")
