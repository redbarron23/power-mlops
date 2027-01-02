# Architecture Decision Records

Short, dated records of the important technical decisions in this project: the context, the options,
what was decided, and what it costs. One page each. They show *why* the platform looks the way it does,
which is the part that automation and coding agents can't own.

New decision: copy [`template.md`](template.md) to `NNNN-short-title.md`, fill it in, add it to the list below.
A decision is never edited away: if it changes, write a new ADR that supersedes the old one.

| ADR | Title | Status | Date |
|---|---|---|---|
| [0001](0001-route-small-by-default.md) | Route to the small local model by default; large only when needed | Accepted | 2026-12 |
| [0002](0002-gateway-loopback-only.md) | Bind the gateway and model servers to 127.0.0.1; master key from the environment | Accepted | 2026-12 |
| [0003](0003-gitops-for-models-and-prompts.md) | Deploy models, prompts and gateway config through GitOps (Argo CD) | Accepted | 2026-12 |
| [0004](0004-serverless-gcp-for-the-public-daily-forecast.md) | Run the public daily forecast serverless on GCP (Cloud Run job, Scheduler, GCS); Kubeflow stays in the home lab | Proposed | 2027-01 |

Candidates for the next ADRs: batch forecast instead of a real-time endpoint (M6), Feast instead of a
homemade feature table (M3), sensitive data never leaves the local models (M5/M6), Kafka only where batch
is not good enough (M1).
