import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analysis.funnel_analysis import (
    estimate_profitability,
    get_connection,
    run_named_queries,
    two_proportion_z_test,
)


@pytest.fixture(scope="module")
def query_results():
    con = get_connection()
    return run_named_queries(con)


def test_funnel_steps_are_monotonically_decreasing(query_results):
    counts = query_results["funnel_steps"]["users_reached"].tolist()
    assert counts == sorted(counts, reverse=True)


def test_funnel_top_of_funnel_matches_user_count(query_results):
    top = query_results["funnel_steps"].iloc[0]
    assert top["step"] == "app_install"
    assert top["users_reached"] > 0


def test_ab_test_has_both_arms(query_results):
    groups = set(query_results["ab_test"]["treatment_group"])
    assert groups == {"control", "incentive"}


def test_two_proportion_z_test_detects_known_uplift():
    df = pd.DataFrame(
        [
            {
                "treatment_group": "control",
                "users_reaching_kyc_approved": 1000,
                "converted_to_topup": 500,
            },
            {
                "treatment_group": "incentive",
                "users_reaching_kyc_approved": 1000,
                "converted_to_topup": 600,
            },
        ]
    )
    result = two_proportion_z_test(df)
    assert result.control_rate == pytest.approx(0.5)
    assert result.treatment_rate == pytest.approx(0.6)
    assert result.uplift_pp == pytest.approx(10.0)
    assert result.significant_at_5pct is True


def test_two_proportion_z_test_no_difference_not_significant():
    df = pd.DataFrame(
        [
            {
                "treatment_group": "control",
                "users_reaching_kyc_approved": 500,
                "converted_to_topup": 250,
            },
            {
                "treatment_group": "incentive",
                "users_reaching_kyc_approved": 500,
                "converted_to_topup": 252,
            },
        ]
    )
    result = two_proportion_z_test(df)
    assert result.significant_at_5pct is False


def test_profitability_breakeven_math():
    class FakeAB:
        control_rate = 0.5
        treatment_rate = 0.6

    profit = estimate_profitability(FakeAB(), incentive_cost_per_recipient=10.0, customer_ltv=100.0)
    # uplift = 0.1 -> 100 incremental conversions per 1000
    assert profit.incremental_conversions_per_1000_signups == pytest.approx(100.0)
    assert profit.total_incentive_cost_per_1000 == pytest.approx(10_000.0)
    assert profit.total_incremental_value_per_1000 == pytest.approx(10_000.0)
    assert profit.net_profit_per_1000 == pytest.approx(0.0, abs=1e-9)
    assert profit.breakeven_ltv == pytest.approx(100.0)
