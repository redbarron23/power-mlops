# power-mlops

End-to-end MLOps project: forecasting German day-ahead electricity prices, built step by step as a Kubeflow pipeline (training, tuning, serving, monitoring), later extended with Databricks and an LLM component.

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

For automated pipelines, SMARD also offers the data as JSON via an API, which is better suited to a scheduled pipeline step than manual downloads.

**Licence and attribution:** check SMARD's terms of use before publishing data or results, and credit the source as "Bundesnetzagentur | SMARD.de".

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

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync            # recreate the environment from pyproject.toml and uv.lock
uv run jupyter lab --no-browser --port 8888
```

### Using the project in VS Code over SSH

VS Code can run an editor window directly on the Mac Studio, where Git and the project environment are installed.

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

## Project status

- [x] Week 1: local kind cluster, Jupyter on the Mac Studio, data lake layout
- [ ] Week 1: Kubeflow Pipelines installed
- [ ] Week 2: first pipeline (load → features → train → evaluate)
- [ ] Week 3: parameters, caching, scheduled runs, MLflow tracking
- [ ] Week 4: hyperparameter tuning with Katib
- [ ] Week 5: model serving with KServe, canary rollout
- [ ] Week 6: monitoring (Prometheus, Grafana, Evidently drift)
- [ ] Week 7: LLM serving and prompt evaluation
- [ ] Week 8: GitOps deployment (Helm, Argo CD) and write-up

