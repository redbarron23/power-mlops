# power-mlops

End-to-end MLOps project: forecasting German day-ahead electricity prices, built step by step as a Kubeflow pipeline (training, tuning, serving, monitoring), later extended with Databricks and an LLM component.

## Architecture

```text
SMARD API/CSV
      |
      v
Bronze  -->  Silver  -->  Gold
raw files     Parquet       model features
      |           |             |
      +-----------+-------------+
                  |
                  v
        Jupyter / Python scripts
                  |
                  v
    Kubeflow pipeline -> MLflow -> model serving
                  |
                  v
       monitoring and LLM evaluation
```

The repository holds code and notebooks. Runtime data is kept outside the repository in `~/data/lake/`, and Kubernetes data services may later be backed by local MinIO storage.

## Data source

Day-ahead wholesale electricity prices from **SMARD**, the electricity market data platform of the Bundesnetzagentur: <https://www.smard.de>

### How to download

1. Open the market data download area (German site: *Marktdaten → Daten herunterladen*).
2. Choose the category **Großhandelspreise** (wholesale prices).
3. Select bidding zone **Deutschland/Luxemburg**, a date range (start with one year) and a resolution. Since October 2025 the day-ahead market trades in 15-minute intervals; hourly is simpler to start with.
4. Download as **CSV** and save it unchanged in the bronze layer (see below).

### Loading quirks

SMARD CSVs use semicolons and German number formatting (comma for decimals, dot for thousands). Timestamps are in German local time, including daylight-saving switches; convert to UTC in the silver layer.

```python
import pandas as pd

df = pd.read_csv("prices.csv", sep=";", decimal=",", thousands=".")
```

For automated pipelines, SMARD also offers the data as JSON via an API, which is better suited to a scheduled pipeline step than manual downloads. This project uses the API:

- `scripts/ingest_smard.py [start-date]` downloads weekly JSON chunks into bronze (default start 2025-01-01; existing chunks are skipped, the newest week is always refreshed).
- `scripts/build_silver.py` rebuilds silver from those chunks: UTC hourly index, float prices, Parquet by year, plus a quick quality report (row count, missing hours, negative prices).

The API timestamps are already UTC epoch milliseconds, so the daylight-saving handling above is only needed for manual CSV downloads.

**Licence and attribution:** check SMARD's terms of use before publishing data or results, and credit the source as "Bundesnetzagentur | SMARD.de".

### Further sources (planned)

- **ENTSO-E Transparency Platform** (<https://transparency.entsoe.eu>): Europe-wide day-ahead load, wind and solar forecasts and cross-border flows. The API needs a free account and a security token; keep the token in `.env` (`ENTSOE_API_TOKEN`), never in Git.
- **RTE éCO2mix** (<https://www.rte-france.com/eco2mix>, bulk data via <https://odre.opendatasoft.com>): French load, generation by source (nuclear, hydro, wind, solar) and exchanges. France is Germany's largest interconnected neighbour, and French nuclear availability moves German prices.

Check each source's terms of use and credit it as it asks.

## Data lake (medallion architecture)

Data is kept outside this repository, in `~/data/lake/`, organised in three layers:

```
~/data/lake/
  bronze/   raw files exactly as downloaded, never edited
    energy/smard/day_ahead_prices/2025/prices_2025.csv
  silver/   cleaned: UTC timestamps, proper numeric types, Parquet
    energy/smard/day_ahead_prices/year=2025/part-0.parquet
  gold/     model-ready features
    energy/features/price_features.parquet
```

Rules:

- **Bronze is immutable.** Never edit raw files; fix the cleaning code and rebuild silver and gold instead.
- **Silver and gold use Parquet**, partitioned by year (`year=2025/`).
- **Every dataset is listed** in `~/data/lake/README.md` with source, download date and licence (lineage).
- Data never goes into Git (`data/` is in `.gitignore`).

Later, the lake moves to MinIO (S3-compatible object storage on the Mac Studio) so pipeline steps running in Kubernetes can read and write it like cloud storage.

## Setup

### Prerequisites

- macOS on the Mac Studio
- [uv](https://docs.astral.sh/uv/)
- Docker Desktop or another Docker-compatible runtime
- [kubectl](https://kubernetes.io/docs/tasks/tools/) and [kind](https://kind.sigs.k8s.io/) for the local Kubernetes environment

For local Kubernetes work, start Docker before creating the kind cluster. A four-core, 16 GB allocation is a practical starting point; reduce it for a lighter laptop setup or increase it if pipeline pods are frequently pending.

### Repository layout

```text
power-mlops/
  notebooks/       exploratory and analysis notebooks
  scripts/         ingestion, silver build, LLM benchmark
  gateway/         local LLM gateway lab (Ollama, MLX, LiteLLM, router)
  src/             reusable Python package code
  pyproject.toml   project dependencies and metadata
  uv.lock          reproducible dependency lockfile
```

Runtime data is intentionally outside the repository:

```text
~/data/lake/
  bronze/
  silver/
  gold/
  README.md
```

### First-run commands

Run these commands from the repository root:

```bash
uv sync                                    # create or refresh .venv
uv run python scripts/ingest_smard.py      # download bronze data from 2025-01-01
uv run python scripts/build_silver.py      # bronze JSON -> silver Parquet
uv run jupyter lab --no-browser --port 8888
```

Check the Python environment and Kubeflow SDK with:

```bash
uv run python -c "import kfp, pandas, pyarrow; print('environment ready')"
kubectl get nodes
kind get clusters
```

### Using the project in VS Code over SSH

VS Code can run an editor window directly on the Mac Studio, where Git and the project environment are installed.

For VS Code's general Remote - SSH setup and troubleshooting, see the [official SSH tutorial](https://code.visualstudio.com/docs/remote/ssh-tutorial).

**On the Studio**

1. Enable **System Settings → General → Sharing → Remote Login**.
2. Allow SSH access for the account you will use.
3. Add your laptop's public SSH key to `~/.ssh/authorized_keys`, or configure the same SSH agent/key flow you use for normal SSH connections.

**On the laptop**

1. Configure `~/.ssh/config` for the Studio. Use your own account name and key path:

   ```sshconfig
   Host studio
     HostName studio.local
     User your-account-name
     IdentityFile ~/.ssh/id_ed25519
   ```

2. Verify the connection before opening VS Code:

   ```bash
   ssh studio
   ```

3. Install the **Remote - SSH** extension in VS Code.
4. Open the Command Palette with `Cmd+Shift+P`, then select:

   ```text
   Remote-SSH: Connect to Host...
   ```

5. Select `studio`, or choose **Add New SSH Host...** if it is not listed. Enter the SSH command, for example `ssh studio`, to add it to VS Code's SSH configuration.
6. When VS Code opens the remote window, confirm that the window indicator in the bottom-left corner reads `SSH: studio`.
7. Select **Open Folder**, enter `/Users/jhourihane/projects/power-mlops` (or the Studio path where this repository is checked out), and select **OK**.

VS Code will install its remote server components on the Studio automatically. From that point, the integrated terminal runs on the Studio and is suitable for project commands such as `uv sync`, running scripts and starting Jupyter. Local laptop VS Code may not see remote-SSH extensions or tools, so install extensions in the remote window when prompted.

### Running Jupyter on the Mac Studio

Jupyter runs on the Mac Studio and is reached from the laptop through an SSH tunnel.

**On the Studio**, start Jupyter in a tmux session so it keeps running after you log out:

```bash
cd ~/projects/power-mlops
/opt/homebrew/bin/tmux new -d -s jupyter '/opt/homebrew/bin/uv run jupyter lab --no-browser --port 8888'
/opt/homebrew/bin/uv run jupyter server list   # shows the URL with the token
```

**On the laptop**, open the tunnel (`command` bypasses Ghostty's SSH wrapper, which can stall it):

```bash
command ssh -N -L 8888:localhost:8888 studio.local
```

Then open `http://127.0.0.1:8888/lab?token=...` in the browser. Shell helpers: `jtun` / `jtunoff` (tunnel only), `jlab` (start Jupyter if needed, open the tunnel, print the token).

**Troubleshooting**

| Symptom | Cause | Fix |
|---|---|---|
| Browser: `ERR_CONNECTION_REFUSED` | Tunnel not running on the laptop | Restart the tunnel; check with `lsof -nP -iTCP:8888 -sTCP:LISTEN` on the laptop |
| Tunnel: `channel 2: open failed: connect failed: Connection refused` | Jupyter stopped on the Studio | Restart Jupyter in tmux (above) |
| Tunnel shows only "Setting up xterm-ghostty terminfo..." and the page won't load | Ghostty's SSH wrapper stalled | Use `command ssh ...` |
| `jupyter server list` shows another port | 8888 was busy | Use that port in the tunnel command |

### Ports and local resources

| Service | Default port | Access |
|---|---:|---|
| JupyterLab | 8888 | Studio SSH tunnel |
| SSH | 22 | Laptop to Studio |
| Ollama (small model) | 11434 | localhost; see `gateway/README.md` |
| MLX server (large model) | 8080 | localhost |
| LiteLLM gateway | 4000 | localhost, master key in `.env` |
| Router | 8000 | localhost |
| Kubeflow / Istio ingress | TBD | Add after installing Kubeflow and record the local port in this table |
| MinIO console/API | TBD | Add after configuring local object storage |

Monitor local resource pressure before installing or restarting workloads:

```bash
docker stats
kubectl get nodes
kubectl get pods -A
kubectl top nodes
kubectl top pods -A
```

Stop Jupyter and delete the kind cluster when the local environment is no longer needed:

```bash
# On the Studio
/opt/homebrew/bin/tmux kill-session -t jupyter

# On the machine running kind
kind delete cluster --name <cluster-name>
```

Jupyter data and downloaded lake files are not removed by these commands. Delete `~/data/lake/` only when that data is explicitly no longer needed.

## Project status

- [x] Week 1: local kind cluster, Jupyter on the Mac Studio, data lake layout
- [x] Week 1: SMARD prices through bronze → silver → gold; wind, solar, load and residual load forecasts through bronze → silver
- [ ] Week 1: Kubeflow Pipelines installed (kind cluster `kind-ml` is up, Kubeflow not yet)
- [ ] Week 2: first pipeline (load → features → train → evaluate). The steps exist as scripts (`build_gold.py`, `train_baseline.py`; naive_24h still beats gradient boosting); not yet a Kubeflow pipeline
- [ ] Week 3: parameters, caching, scheduled runs, MLflow tracking
- [ ] Week 4: hyperparameter tuning with Katib
- [ ] Week 5: model serving with KServe, canary rollout
- [ ] Week 6: monitoring (Prometheus, Grafana, Evidently drift)
- [ ] Week 7: LLM serving and prompt evaluation
- [ ] Week 8: GitOps deployment (Helm, Argo CD) and write-up

Design decisions are recorded as short Architecture Decision Records in [`docs/adr/`](docs/adr/README.md): context, options, decision, cost.

Work is tracked as a simulated energy-company backlog (trading, grid operations, risk): see [`docs/BACKLOG.md`](docs/BACKLOG.md), generated from `scripts/backlog.py`, which can also create the GitHub issues (38 tasks in 6 milestones, including AWS, Bedrock, RAG, a GPU job, streaming, a feature store and AI security) and put them on a GitHub Projects board (`uv run python scripts/backlog.py issues --project`).

Side lab (done ahead of week 7): local LLM gateway with a small/large router and a finance benchmark, see [`gateway/README.md`](gateway/README.md).

