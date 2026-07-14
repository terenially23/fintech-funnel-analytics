"""
Core analysis module for the fintech sign-up funnel project.

Loads the synthetic events/users CSVs into DuckDB, runs the funnel/cohort/A-B
queries defined in sql/funnel_queries.sql, and adds statistical + business
framing on top:

  - a two-proportion z-test on the incentive A/B test (is the uplift real?)
  - a profitability estimate (incremental conversions * LTV - incentive cost)

Designed to be imported by both the dashboard (dashboard/app.py) and any
ad-hoc notebook/script.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SQL_DIR = ROOT / "sql"


def get_connection() -> duckdb.DuckDBPyConnection:
    """Return an in-memory DuckDB connection with users/events tables loaded."""
    con = duckdb.connect(database=":memory:")
    users_path = str(DATA_DIR / "users.csv").replace("\\", "/")
    events_path = str(DATA_DIR / "events.csv").replace("\\", "/")
    con.execute(f"CREATE TABLE users AS SELECT * FROM read_csv_auto('{users_path}')")
    con.execute(f"CREATE TABLE events AS SELECT * FROM read_csv_auto('{events_path}')")
    return con


def _split_sql_statements(sql_text: str) -> list[str]:
    statements = []
    for raw in sql_text.split(";"):
        stmt = "\n".join(
            line for line in raw.splitlines() if not line.strip().startswith("--")
        ).strip()
        if stmt:
            statements.append(stmt)
    return statements


def run_named_queries(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    """Run each of the 4 queries in funnel_queries.sql and return as DataFrames."""
    sql_text = (SQL_DIR / "funnel_queries.sql").read_text()
    statements = _split_sql_statements(sql_text)
    names = ["funnel_steps", "weekly_cohorts", "ab_test", "by_country"]
    return {name: con.execute(stmt).df() for name, stmt in zip(names, statements)}


@dataclass
class ABTestResult:
    control_n: int
    control_conversions: int
    treatment_n: int
    treatment_conversions: int
    control_rate: float
    treatment_rate: float
    uplift_pp: float
    z_stat: float
    p_value: float
    significant_at_5pct: bool


def two_proportion_z_test(ab_df: pd.DataFrame) -> ABTestResult:
    """
    Two-proportion z-test comparing incentive vs control conversion rate to
    first_topup. ab_df is the output of the 'ab_test' query (one row per
    treatment_group).
    """
    control = ab_df[ab_df.treatment_group == "control"].iloc[0]
    treatment = ab_df[ab_df.treatment_group == "incentive"].iloc[0]

    n1, x1 = int(control.users_reaching_kyc_approved), int(control.converted_to_topup)
    n2, x2 = int(treatment.users_reaching_kyc_approved), int(treatment.converted_to_topup)

    p1, p2 = x1 / n1, x2 / n2
    p_pool = (x1 + x2) / (n1 + n2)
    se = (p_pool * (1 - p_pool) * (1 / n1 + 1 / n2)) ** 0.5
    z = (p2 - p1) / se
    p_value = 2 * (1 - stats.norm.cdf(abs(z)))

    return ABTestResult(
        control_n=n1,
        control_conversions=x1,
        treatment_n=n2,
        treatment_conversions=x2,
        control_rate=p1,
        treatment_rate=p2,
        uplift_pp=(p2 - p1) * 100,
        z_stat=float(z),
        p_value=float(p_value),
        significant_at_5pct=bool(p_value < 0.05),
    )


@dataclass
class ProfitabilityEstimate:
    incremental_conversions_per_1000_signups: float
    incentive_cost_per_recipient: float
    customer_ltv: float
    total_incentive_cost_per_1000: float
    total_incremental_value_per_1000: float
    net_profit_per_1000: float
    breakeven_ltv: float


def estimate_profitability(
    ab_result: ABTestResult,
    incentive_cost_per_recipient: float = 8.0,
    customer_ltv: float = 65.0,
) -> ProfitabilityEstimate:
    """
    Translate the A/B uplift into a £ profitability estimate per 1,000
    sign-ups reaching KYC-approved, assuming the incentive is offered to all
    of them (matching the treatment arm of the experiment).
    """
    uplift_rate = ab_result.treatment_rate - ab_result.control_rate
    incremental_conversions = uplift_rate * 1000
    total_cost = incentive_cost_per_recipient * 1000
    total_incremental_value = incremental_conversions * customer_ltv
    net_profit = total_incremental_value - total_cost
    breakeven_ltv = total_cost / incremental_conversions if incremental_conversions > 0 else float("inf")

    return ProfitabilityEstimate(
        incremental_conversions_per_1000_signups=incremental_conversions,
        incentive_cost_per_recipient=incentive_cost_per_recipient,
        customer_ltv=customer_ltv,
        total_incentive_cost_per_1000=total_cost,
        total_incremental_value_per_1000=total_incremental_value,
        net_profit_per_1000=net_profit,
        breakeven_ltv=breakeven_ltv,
    )


def main():
    con = get_connection()
    results = run_named_queries(con)

    print("=== Funnel step conversion ===")
    print(results["funnel_steps"].to_string(index=False))

    print("\n=== Weekly cohort conversion to first_transaction ===")
    print(results["weekly_cohorts"].to_string(index=False))

    print("\n=== Conversion rate by country ===")
    print(results["by_country"].to_string(index=False))

    print("\n=== A/B test: incentive vs control (first_topup conversion) ===")
    print(results["ab_test"].to_string(index=False))

    ab_result = two_proportion_z_test(results["ab_test"])
    print(f"\nControl conversion:   {ab_result.control_rate:.2%} (n={ab_result.control_n})")
    print(f"Treatment conversion: {ab_result.treatment_rate:.2%} (n={ab_result.treatment_n})")
    print(f"Uplift: {ab_result.uplift_pp:+.2f} pp | z={ab_result.z_stat:.2f} | p={ab_result.p_value:.4f}")
    print(f"Significant at 5%: {ab_result.significant_at_5pct}")

    profit = estimate_profitability(ab_result)
    print("\n=== Profitability estimate (per 1,000 sign-ups reaching KYC-approved) ===")
    print(f"Incremental conversions: {profit.incremental_conversions_per_1000_signups:.1f}")
    print(f"Incentive cost:          GBP {profit.total_incentive_cost_per_1000:,.0f}")
    print(f"Incremental LTV value:   GBP {profit.total_incremental_value_per_1000:,.0f}")
    print(f"Net profit:              GBP {profit.net_profit_per_1000:,.0f}")
    print(f"Break-even LTV needed:   GBP {profit.breakeven_ltv:.2f}")


if __name__ == "__main__":
    main()
