# 0003. Deploy models, prompts and gateway config through GitOps

- **Status:** Accepted
- **Date:** 2026-12
- **Stakeholders:** platform, risk, trading

## Context

Models, prompts, routing rules and guardrail settings all change what the platform answers. In a bank, insurer
or energy trader, risk and audit ask the same questions of each change: who approved it, what exactly went live,
was it tested, and how fast can we undo it? Manual `kubectl apply`, editing config on the server, or a
notebook that pushes a model straight to the endpoint can't answer those questions.

## Options considered

1. **Manual or scripted deploys** (kubectl, a deploy script). Fast to start. No review, no audit trail, rollback by memory.
2. **CI pushes to the cluster** (pipeline runs `kubectl apply` or `helm upgrade`). Automated, but the pipeline needs
   cluster credentials and the cluster can drift from what Git says.
3. **GitOps with Argo CD** (the cluster pulls the desired state from Git). Every change is a reviewed PR; drift is
   detected and corrected; rollback is a revert. Needs Argo CD and some discipline about what lives in Git.

## Decision

Use GitOps with Argo CD for everything that changes behaviour in production: KServe model versions, the LiteLLM
model list and routing rules, guardrail settings and system prompts. A new model version arrives as an automated PR;
merge deploys it, with a canary and an evaluation gate before full traffic.

## Consequences

- Audit trail for free: commit, reviewer and date for every model and prompt change, which model risk and audit can read.
- Rollback is a Git revert, measured in minutes, and tested on purpose.
- No cluster credentials in CI; the cluster pulls.
- Slower for quick experiments: experiments stay in notebooks and MLflow, only releases go through Git.
- Secrets never go in Git; they come from the environment or a secret store (see ADR 0002).
- Cost: Argo CD and Argo Rollouts on kind, a little CPU and memory.

## Evidence and revisit

Show one model release, one forced rollback and one prompt rollback end to end (M3 and M5 tasks). Revisit if the
platform moves to a managed service whose own release process gives the same review, audit and rollback
(for example SageMaker or Vertex AI model registry with approval steps).
