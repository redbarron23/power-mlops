# 0004. Run the public daily forecast serverless on GCP

- **Status:** Proposed
- **Date:** 2027-01
- **Stakeholders:** platform, trading, finance (FinOps)

## Context

The public daily forecast (backlog: "Public daily forecast service with an incident log") must be published by
10:00 Europe/Berlin every day, with a 99% on-time SLO, for at least 6 months. The job is small: fetch SMARD,
ENTSO-E, RTE and weather data, build features, train or load a gradient-boosting model, predict 96 quarter-hours
with an 80% band, and write a few files. It needs a few minutes of one CPU once a day. No GPU.

The home lab (Mac Studio, kind, Kubeflow) is for learning. It is not a production host: it sleeps, moves house,
and is unattended while travelling.

## Options considered

1. **Mac Studio at home** (cron or launchd). Free. No availability guarantee; not credible as "production".
2. **GKE with Kubeflow** (same stack as the home lab). Consistent, but a cluster that runs all month costs tens of
   euros or more for a job that runs a few minutes a day.
3. **GitHub Actions cron plus GitHub Pages.** Free, but scheduled runs can be delayed or skipped at busy times,
   which puts the 10:00 SLO at risk.
4. **Serverless on GCP:** Cloud Scheduler triggers a Cloud Run job; results go to Cloud Storage and a static public
   page. Pay per run; free tiers likely cover most of it.

## Decision

Option 4. Serverless on GCP, built with Terraform, deployed from GitHub Actions through Workload Identity
Federation (no service-account keys).

| Part | Service |
|---|---|
| Daily run | Cloud Run job (container from Artifact Registry) |
| Trigger | Cloud Scheduler, about 08:30 Europe/Berlin, with one automatic retry |
| Data, models, forecasts | Cloud Storage (Parquet and JSON, versioned objects) |
| Public page and JSON API | Static HTML and JSON in a public bucket (or Firebase Hosting) |
| Secrets | Secret Manager (ENTSOE_API_TOKEN) |
| SLO and alerts | Cloud Monitoring: job failure, and forecast JSON not updated by 10:00 |
| Cost guard | Billing budget with alerts at EUR 5 and EUR 10 |

Kubeflow and KServe stay in the home lab for learning and experiments.

## Consequences

- Expected cost: about EUR 0-5 a month (check with the GCP pricing calculator before go-live; the budget alert is
  created first).
- Matches the GCP stack named in the RIZM forecasting-owner ad and gives a concrete FinOps story: right-size the
  platform to the workload.
- Two environments to keep consistent (home lab and GCP): the same container image runs in both.
- Cold start and quotas are irrelevant for a once-a-day batch job; revisit if an online API with real traffic is
  needed.
- Own billing account, not an employer's. Only public data; no personal data.
