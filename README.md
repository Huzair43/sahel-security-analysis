# Sahel Security Analysis

An open-source intelligence platform analyzing armed conflict dynamics and their economic consequences in Burkina Faso, Mali, and Niger, built on ACLED data, Bayesian modeling, and a RAG-powered AI analyst.

**Live demo:** [sahel-security-analysis.onrender.com](https://sahel-security-analysis.onrender.com/)
First load takes 30 to 60 seconds: the free Render instance spins down when idle.

---

![Conflict map](docs/screenshots/conflict-map.png)

*23,156 ACLED incidents rendered with Plotly WebGL. Marker size encodes fatalities,
colour encodes event type, filtering runs entirely in the browser.*

---

## What it does

- Visualizes 23,000+ conflict incidents on an interactive WebGL map with real-time client-side filtering
- Tracks monthly trends and projects a 6-month baseline via linear regression; the temporal notebook also detects anomalies (Z-score)
- Identifies geographic hotspots and most active armed groups
- Quantifies the conflict-inflation relationship through a Bayesian hierarchical model (PyMC, ArviZ)
- Exposes an AI analyst powered by a RAG pipeline: answers are constrained to context retrieved from the ACLED dataset

The Flask dashboard has a responsive workspace with a navy sidebar, a light
analytical canvas, and a persistent dark mode. Navigation updates the content
without reloading the shell or losing the analyst conversation. IBM Plex fonts
are served locally with `font-display: swap`; the interface does not wait on an
external font service.

The interface follows the restrained dashboard principles in
[Impeccable's Operate guide](https://github.com/pbakaus/impeccable/blob/main/skill/reference/operate.md):
precise headings, persistent filter labels, source and dataset coverage near
the analysis, stable metric values, and consistent controls. The dataset
assistant states explicitly that it uses the full study dataset independently
of page filters.

- Country and year filters carry across the overview, trends and hotspots.
- The map offers incident and density layers, event filters, shareable views,
  selection exports, and a fit-to-selection control. Zoom is available through
  visible +/− buttons, the mouse wheel and two-finger pinching, including in
  the enlarged view.
- Tables support search, sorting, pagination, and CSV export of matching rows.
- Charts can be enlarged or downloaded as PNGs. Their library loads after the
  page content so the dashboard remains readable during loading.
- Navigation and action icons share one local SVG collection in
  `flask_app/static/icons.svg`, with consistent strokes, explicit sort direction,
  and distinct image export, map framing and notification symbols.
- Page search opens with `Ctrl+K` or `⌘K`. Tabs, dialogs and mobile navigation
  support the keyboard, visible focus, and reduced-motion preferences.

![Overview](docs/screenshots/overview.png)

*Key metrics, distribution by country and by event type, monthly trend.*

Also available: [mobile layout](docs/screenshots/overview-mobile.png) and
[dark theme](docs/screenshots/overview-dark.png), plus the
[icon collection](docs/screenshots/icons.png).

![Trend and projection](docs/screenshots/trends-forecast.png)

*Rolling averages, fitted linear trend and a 6-month baseline projection.*

Both dashboards count every calendar month between the first and last
matching records. A zero means the dataset contains no matching record for
that month. It does not establish that no incident occurred. The six-month
baseline extends the fitted line and floors negative projections at zero.
With only one month, the dashboards show the observation and omit the trend
and projection. R² is unavailable for constant counts.

![AI analyst](docs/screenshots/ai-chat.png)

*The persistent analyst panel offers suggested questions and conversation
controls. Answers use retrieved ACLED context when a configured provider is
available; the panel reports provider availability explicitly.*

---

## Versions

| Branch | Stack | Status |
|---|---|---|
| `main` | Flask, Plotly WebGL, RAG chatbot, Render | Live |
| `streamlit` | Streamlit, Folium | Preserved |

The project was originally built with Streamlit. It was migrated to Flask to support a production deployment with a RAG chatbot, WebGL map performance at 23k points, and full control over the frontend design.

---

## Architecture

```
flask_app/
├── routes/          # Page blueprints (overview, map, trends, hotspots, bayesian, about)
├── api/             # JSON endpoints (map points, chart data, chat)
├── chat/
│   ├── rag.py             # Intent detection + Pandas retrieval + prompt builder
│   ├── backend_local.py   # Gemma via Ollama (local Docker)
│   └── backend_groq.py    # Llama 3.1 via Groq API (production)
├── utils/
│   ├── data_loader.py     # lru_cache data loading
│   └── views.py           # Shared filters and page metadata
├── theme.py         # Design system: colour palettes + global Plotly template
├── static/
│   ├── css/         # Light/dark design tokens and responsive components
│   └── js/          # Navigation, tables, chart controls and persistent chat
└── templates/       # Jinja2 views, shared filters and SVG icon components
```

---

## RAG chatbot

The AI analyst uses a two-stage pipeline:

1. **Retrieval:** intent detection extracts countries, years, and event types from the question, then queries the ACLED DataFrame with Pandas to build structured context (incident counts, fatalities, top actors, yearly trend).
2. **Generation:** the context is injected into a system prompt sent to the LLM. The model answers strictly from the retrieved data.

**Local setup:** Gemma via Ollama, containerized with Docker Compose.
**Production:** switched to Groq API (Llama 3.1 8B) after identifying that Ollama containers require 8GB+ RAM, exceeding free-tier cloud limits.

---

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Flask 3, Gunicorn, flask-compress |
| Data | Pandas, NumPy |
| Visualization | Plotly (WebGL, 23k points without lag) |
| Bayesian model | PyMC 5, ArviZ |
| AI / RAG | Groq API (prod), Ollama + Gemma (local) |
| Deployment | Render, Docker Compose |
| Data source | ACLED API (OAuth2), IMF DataMapper API |

---

## Quickstart

### Flask app (local)

Use Python 3.12 or newer. Docker and Render use the 3.12 series, configured
with `.python-version` ([Render version selection](https://render.com/docs/python-version)).

```bash
python -m venv .venv
source .venv/bin/activate   # macOS, Linux
pip install -r requirements.txt
cp .env.example .env        # fill GROQ_API_KEY or set CHAT_BACKEND=local
python run.py
```

On Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

App available at `http://localhost:5000`.
The local runner automatically reloads edited templates.
The local development server has debug mode disabled by default. Set
`FLASK_DEBUG=1` explicitly when developing. Production uses Gunicorn.
Maps use OpenStreetMap tiles and do not require a basemap API key.

### With local AI (Gemma via Ollama)

```bash
# Install Ollama: https://ollama.com/download
ollama pull gemma2:2b
```

Set in `.env`:

```
CHAT_BACKEND=local
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=gemma2:2b
```

Then run `python run.py`.

### Full Docker setup (Flask + Ollama)

```bash
docker compose up --build
```

Requires Docker Compose 2.24 or newer. Compose waits for Ollama to become
healthy and for the selected model to finish downloading before starting Flask.
The `.env` file is optional for this local setup. The Ollama API is exposed
only on localhost.

### Streamlit version

```bash
streamlit run app/Overview.py
```

### Refresh ACLED data

Set `ACLED_USERNAME` and `ACLED_PASSWORD` in `.env`, adjust the collection
dates if needed, then run `python main.py`. The pipeline saves the original
API response, the cleaned incidents and all three monthly aggregates. Collection
stops on an API error or a full page that contributes no new event IDs.
The pipeline writes the four dashboard CSVs to a temporary directory before
replacing the existing files. If a replacement fails, it restores the files
already replaced. A completed raw snapshot remains available for diagnosis.

Run one refresh at a time. Each replacement is atomic, but the four files
change in sequence. Restart the dashboards after a successful refresh to
clear their in-memory caches. Flask caches the map JSON per worker and sends
an ETag so browsers can revalidate unchanged data without downloading it again.

### Development checks

```bash
pip install -r requirements-dev.txt
python -m pytest -q
ruff check .
pip-audit
docker compose config -q
```

The tests cover Flask pages and APIs, chat providers with mocked responses,
RAG filters, ACLED pagination and token refresh, dataset consistency,
Streamlit interactions, and frontend JavaScript. Node.js is required for
the JavaScript regression check; that check is skipped if Node is absent.

For desktop and mobile browser checks, use Node.js 24 or newer:

```bash
npm ci
npx playwright install chromium
npm run test:ui
```

The browser suite starts and stops its own Flask server on port 5052. It covers
navigation, theme persistence, shared filters, tables and exports, map layers,
keyboard controls, chat interactions with a mocked provider, and automated
accessibility checks of the interface in both themes. Plotly's generated chart
internals are excluded from the automated accessibility scan. Python remains
the only runtime required to serve the dashboard; Node is used for development
checks. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to use an existing Chromium binary.

### Analysis notebooks

Install the optional notebook dependencies with
`pip install -r requirements-analysis.txt`. Notebooks 03 and 04 run from the
committed data without API credentials. Notebook 04 keeps historical source
exploration in Markdown and uses the saved IMF observations by default; set
`REFRESH_IMF_DATA=1` to fetch updated historical estimates. Notebook 01 requires
the original aggregate ACLED export in `data/raw/`, which is not tracked.
Notebook 05 runs the PyMC models and saves every posterior draw; full sampling
is separate from the application regression tests.

---

## Bayesian model

We fit a Bayesian hierarchical linear regression to test whether conflict intensity (ACLED) predicts national inflation (IMF):

```
inflation(t) = α_country + β x conflict_z(t-1) + ε

Priors:
  α_country ~ Normal(μ_α, σ_α)   # country-specific intercept
  μ_α       ~ Normal(4, 3)
  σ_α       ~ HalfNormal(2)
  β         ~ Normal(0, 1.5)      # shared conflict effect
  σ         ~ HalfNormal(4)
```

**Result:** β = -0.416, 94% HDI [-2.302, +1.399]. The HDI includes zero: the model does not establish a positive or negative association at the country-year aggregation level. The small sample (N=12) and the mismatch between local conflict dynamics and national CPI limit precision. This observational regression does not establish causality.

Configured with NUTS, 4 chains x 4,000 draws, 3,000 tuning steps and
`target_accept=0.99`. The committed visualization file contains 1,000 saved
draws; the summary statistics were calculated on the full fitted posterior.

---

## Data

| Source | Coverage | Access |
|---|---|---|
| ACLED | 23,156 incidents, Jan 2020 to Mar 2025 | OAuth2 API |
| IMF DataMapper | Annual CPI, 2018 to 2024 | Public API |

---

## Project structure

```
sahel-security-analysis/
├── flask_app/          # Flask application
├── app/                # Streamlit version (branch: streamlit)
├── data/processed/     # Preprocessed CSV files (tracked in git)
├── notebooks/          # Analysis notebooks (EDA, Bayesian model)
├── src/                # ACLED data pipeline
├── docker-compose.yml  # Local Docker setup (Flask + Ollama)
├── Dockerfile
├── render.yaml         # Render deployment config
├── run.py
└── requirements.txt
```

---

## Author

Ousaïrou Bagagnan, Data Science Student
