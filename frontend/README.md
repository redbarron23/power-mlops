# Price assistant front end (prototype)

One HTML file with no build step: open `index.html` in a browser.

- **Sample data.** Prices, wind, sun and demand are made up. Nothing is read from SMARD or the data lake.
- **No model yet.** The five answers are fixed sentences filled with calculated figures, and typed questions are matched by keyword.
- **The number check is real.** Every figure in an answer must appear in the data, or the answer is held back.

Next: a small FastAPI service around `src/power_mlops/prices.py`, then this page reads from it, then the ADK agent (#53) writes the explanation.

It loads its fonts from Google Fonts and falls back to system fonts offline.
