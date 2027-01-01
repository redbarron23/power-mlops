# Incident log

Every incident of the public daily forecast, newest first. Write the entry within a day. No blame, just facts.

| Date | Impact | Cause | Fix | Follow-up |
|---|---|---|---|---|
| YYYY-MM-DD | e.g. forecast published at 10:40 (late), 1 day | e.g. SMARD API timeout, no retry | added retry with backoff | alert on ingestion lag |

## How to write an entry

- **Impact:** what a user saw (late, missing, wrong numbers) and for how long.
- **Cause:** the root cause, not only the symptom.
- **Fix:** what restored the service.
- **Follow-up:** what stops it from happening again, with a backlog issue link.
