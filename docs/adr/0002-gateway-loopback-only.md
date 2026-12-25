# 0002. Bind the gateway and model servers to 127.0.0.1; master key from the environment

- **Status:** Accepted
- **Date:** 2026-12
- **Stakeholders:** platform (operations), risk (security)

## Context

The Mac Studio runs Ollama (port 11434), the MLX server (8080), the LiteLLM gateway (4000) and the router (8000)
on a home network shared with other devices. LiteLLM listens on `0.0.0.0` by default, which exposes it to the
whole network, and Ollama has no authentication of its own. The models must still be reachable from the laptop.

## Options considered

1. **Listen on all interfaces** (`0.0.0.0`). Easiest access from any device; anyone on the network can use the
   models, and Ollama without a key.
2. **Listen on all interfaces with a firewall or router rules.** Works, but security depends on extra moving parts
   that are easy to get wrong at home.
3. **Loopback only (`127.0.0.1`) and reach it through SSH tunnels or Tailscale (chosen).** Nothing is reachable
   from the network; remote access is authenticated by SSH or the tailnet.

## Decision

All four services bind to `127.0.0.1` (the gateway and router are started with `--host 127.0.0.1`).
The LiteLLM master key comes from `.env` via `os.environ/LITELLM_MASTER_KEY`; `.env` is in `.gitignore` and never committed.
The router reads the key from the environment and only sends the header when the key is set. Laptops connect through SSH tunnels.

## Consequences

- No unauthenticated model endpoint on the home network; the gateway is the single, keyed entry point.
- Slightly more friction: each client needs a tunnel (or Tailscale), and other household devices cannot call the models directly.
- One shared master key is still too coarse: everyone using it has full access and no budget. That is the next step,
  not a reason to open the ports.

## Evidence and revisit

Evidence: `gateway/README.md` (start commands, the `0.0.0.0` warning) and the fix applied in December 2026 after
the gateway was first started with LiteLLM's default binding.
Revisit with home-ai-lab task H1: **virtual keys per user and app, with model allow-lists, budgets and rate limits**,
reached over Tailscale. That supersedes the single master key for day-to-day use (keep the master key for administration only).
