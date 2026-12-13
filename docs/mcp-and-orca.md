# MCP and Orca in power-mlops

Model Context Protocol (MCP) lets an agent discover and call tools supplied by a server. A tool could check service health or fetch a specific pipeline status. The server defines what the agent can ask it to do.

| Component | Role in this repo |
| --- | --- |
| [LLM router](../gateway/router.py) | Accepts chat requests at `POST /v1/chat/completions` and exposes `GET /health`. |
| Ollama | Runs the local model on Studio. Jupyter can call it at `127.0.0.1:11434`. |
| Orca | Gives you a workspace and can coordinate agents. |
| MCP server | Offers named tools for agents to discover and call. This repo provides `router_health`. |

## Start with the router you already have

Run this from your laptop to check the service on Studio:

```sh
ssh -4 studio '/usr/bin/curl -fsS --max-time 5 http://127.0.0.1:8000/health >/dev/null && printf "Router service health endpoint responded\\n"'
```

This is a plain HTTP check. A successful response confirms that the endpoint answers. Routing to Ollama and cloud fallback behavior require separate verification.

## What an MCP call would look like

The [`router_health` tool](../gateway/router_health_mcp.py) calls that endpoint and returns `ok` or `unavailable`. It runs over stdio and opens no listening port. Run the launch command from the repository root on Studio. For a fresh checkout, run `uv sync --locked` first. The launch command uses the existing project environment without syncing it.

```sh
uv run --no-sync python -B gateway/router_health_mcp.py
```

The tool checks HTTP status only. If the router is unavailable, check the `power-mlops-router` tmux session on Studio.

Orca accepts its launch command or server URL under **Settings → MCP servers**. Use the server’s **Agents** and **Workspaces** settings to limit access. In a supported Orca chat, `/mcp` shows available servers.

## Add multiple agents when the task needs them

Start with one agent and one read-only tool. For a later multi-agent run, one worker could check service health while another reviews the expected routing behavior. The coordinator can combine their findings into a single report.

Keep Studio’s Ollama endpoint and private notebook data accessible only to the intended local workflow. A cloud-backed agent may send tool output to its provider even when the tool server runs locally. Keep Studio SSH credentials and private MCP tools out of cloud-agent sessions.

[Model Context Protocol overview](https://modelcontextprotocol.io/docs/learn/architecture) · [Orca MCP setup](https://orca.dev/docs/agents/mcp-servers) · [Orca orchestration](https://orca.dev/docs/cli/orchestration)
