# Sign-up Funnel & Incentive Profitability Analytics

<p align="center">
  <a href="https://fintech-funnel-analytics-tlly23.streamlit.app/">
    <img src="https://img.shields.io/badge/Live%20Demo-Open%20Dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" alt="Live Demo">
  </a>
</p>

A fintech product-analytics project: model a neobank sign-up funnel, run an
A/B test on a conversion incentive, and translate the result into a
profitability decision — not just a metric.

Built with Python, SQL (DuckDB), and Streamlit.

<!-- Add a screenshot of the running dashboard here, e.g.:
![Dashboard screenshot](docs/dashboard-screenshot.png)
-->

## The problem

Growth teams at consumer fintechs constantly ask two questions:

1. Where in the sign-up funnel (install → sign-up → KYC → first top-up →
   first transaction) are we losing the most users?
2. If we offer an incentive (e.g. a fee-free first month) to push users
   through a sticking point, does it actually convert — and is it worth
   the money?

This project answers both using a synthetic but realistic event dataset
(20,000 users, 6-step funnel, randomised incentive assignment).

## What it does

- **Funnel analysis** — step-by-step conversion and drop-off rates, computed
  in SQL (`sql/funnel_queries.sql`) against a DuckDB table.
- **Cohort analysis** — weekly sign-up cohort conversion rates, and
  conversion by country.
- **A/B test** — a two-proportion z-test on whether the "fee-free first
  month" incentive changes conversion at the biggest drop-off point
  (KYC-approved → first top-up).
- **Profitability calculator** — turns the statistical result into a
  business decision: incremental conversions × customer LTV, minus the cost
  of the incentive, with an interactive break-even calculator in the
  dashboard.

## Key finding

The incentive produces a real, statistically significant lift in conversion
(**+10.3 percentage points, p < 0.0001**) — but at the assumed cost (£8/user)
and customer LTV (£65), **it is not profitable**: the break-even LTV is
£77.42. This is deliberately the headline result, because "the A/B test
worked" and "the incentive is worth paying for" are different questions —
distinguishing them is the actual job.

## Project structure

```
fintech-funnel-analytics/
├── data_gen/generate_events.py   # synthetic event-log generator
├── data/                         # generated CSVs (users.csv, events.csv)
├── sql/funnel_queries.sql        # funnel, cohort, A/B, and country queries
├── analysis/funnel_analysis.py   # DuckDB loading, z-test, profitability calc
├── dashboard/app.py              # Streamlit dashboard
├── tests/test_funnel_analysis.py # unit tests for the stats/profitability logic
└── requirements.txt
```

## How to run

```bash
python -m venv .venv
source .venv/Scripts/activate       # Windows Git Bash; use .venv/bin/activate on macOS/Linux
pip install -r requirements.txt

# 1. generate the synthetic dataset
python data_gen/generate_events.py

# 2. run the analysis in the terminal
python analysis/funnel_analysis.py

# 3. or launch the interactive dashboard
streamlit run dashboard/app.py
```

Run the tests with:

```bash
pytest tests/
```

## Design notes

- Data is synthetic and generated with a fixed random seed for
  reproducibility — no real user data is used anywhere.
- DuckDB is used instead of SQLite/Postgres because it queries CSVs directly
  with full SQL (window functions, etc.) with zero setup — a good fit for a
  self-contained analytics project.
- The profitability calculator is intentionally interactive (Streamlit
  sliders for incentive cost and LTV) rather than a single hard-coded
  number, since those assumptions are exactly what a stakeholder would want
  to stress-test.

## Future work

- Segment the incentive effect by cohort (country, sign-up week, plan tier)
  instead of a single pooled A/B result — the uplift is unlikely to be
  uniform across segments.
- Replace the fixed-horizon z-test with a sequential/always-valid testing
  approach, so the experiment could be monitored and stopped early in a
  real deployment.
- Replace the constant assumed LTV with a simple cohort-based LTV model
  (e.g. observed 90-day revenue by cohort) instead of a single slider value.
- Turn the one-off generation script into a small scheduled pipeline
  (e.g. dbt or Airflow) if this were fed by a real, continuously-updating
  event stream.
- ~~Deploy the dashboard (Streamlit Community Cloud) for a live, clickable
  demo link rather than requiring a local `streamlit run`.~~
  **✅ Done (15/07/2026)** — [live demo](https://fintech-funnel-analytics-tlly23.streamlit.app/)
- Extend the funnel beyond a single linear path to support branching /
  re-entry (e.g. users who drop off and return weeks later).
