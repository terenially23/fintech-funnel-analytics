"""
Streamlit dashboard for the fintech sign-up funnel & incentive-profitability
project. Run with:

    streamlit run dashboard/app.py
"""
import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analysis.funnel_analysis import (
    estimate_profitability,
    get_connection,
    run_named_queries,
    two_proportion_z_test,
)

st.set_page_config(page_title="Sign-up Funnel & Incentive Analytics", layout="wide")

st.title("Sign-up Funnel & Incentive Profitability Analytics")
st.caption(
    "Synthetic neobank data: app install -> signup -> KYC -> first top-up -> "
    "first transaction, with a randomised 'fee-free first month' incentive."
)


@st.cache_data
def load_results():
    con = get_connection()
    results = run_named_queries(con)
    return {name: df for name, df in results.items()}


results = load_results()
ab_result = two_proportion_z_test(results["ab_test"])

# --- Funnel chart -----------------------------------------------------------
st.header("1. Sign-up funnel")
funnel_df = results["funnel_steps"]

fig_funnel = go.Figure(
    go.Funnel(
        y=funnel_df["step"],
        x=funnel_df["users_reached"],
        textposition="inside",
        textinfo="value+percent initial",
    )
)
fig_funnel.update_layout(margin=dict(t=10, b=10))
st.plotly_chart(fig_funnel, use_container_width=True)
st.dataframe(funnel_df, use_container_width=True, hide_index=True)

col1, col2 = st.columns(2)

with col1:
    st.header("2. Weekly cohort conversion")
    st.line_chart(
        results["weekly_cohorts"].set_index("signup_week")["conversion_rate_pct"]
    )
    st.caption("Conversion rate (signup -> first_transaction) by sign-up week cohort.")

with col2:
    st.header("3. Conversion by country")
    st.bar_chart(results["by_country"].set_index("country")["conversion_rate_pct"])
    st.caption("Conversion rate (signup -> first_transaction) by country.")

# --- A/B test -----------------------------------------------------------
st.header("4. Incentive A/B test: fee-free first month")

m1, m2, m3, m4 = st.columns(4)
m1.metric("Control conversion", f"{ab_result.control_rate:.1%}")
m2.metric("Incentive conversion", f"{ab_result.treatment_rate:.1%}", f"{ab_result.uplift_pp:+.2f} pp")
m3.metric("z-statistic", f"{ab_result.z_stat:.2f}")
m4.metric("p-value", f"{ab_result.p_value:.4f}", "significant" if ab_result.significant_at_5pct else "not significant")

st.caption(
    f"Two-proportion z-test on first_topup conversion, control n={ab_result.control_n:,}, "
    f"treatment n={ab_result.treatment_n:,}."
)

# --- Profitability calculator -----------------------------------------------------------
st.header("5. Incentive profitability calculator")
st.caption(
    "The uplift is statistically real -- but is it worth paying for? "
    "Adjust the assumptions below to see when the incentive breaks even."
)

pc1, pc2 = st.columns(2)
with pc1:
    incentive_cost = st.slider("Incentive cost per recipient (GBP)", 1.0, 30.0, 8.0, 0.5)
with pc2:
    customer_ltv = st.slider("Assumed customer LTV (GBP)", 10.0, 200.0, 65.0, 5.0)

profit = estimate_profitability(ab_result, incentive_cost, customer_ltv)

p1, p2, p3, p4 = st.columns(4)
p1.metric("Incremental conversions / 1,000 sign-ups", f"{profit.incremental_conversions_per_1000_signups:.1f}")
p2.metric("Total incentive cost / 1,000", f"GBP {profit.total_incentive_cost_per_1000:,.0f}")
p3.metric("Incremental value / 1,000", f"GBP {profit.total_incremental_value_per_1000:,.0f}")
p4.metric(
    "Net profit / 1,000",
    f"GBP {profit.net_profit_per_1000:,.0f}",
    delta_color="normal" if profit.net_profit_per_1000 >= 0 else "inverse",
)

if profit.net_profit_per_1000 < 0:
    st.warning(
        f"At these assumptions the incentive is **not profitable**. "
        f"Customer LTV would need to be at least GBP {profit.breakeven_ltv:.2f} "
        f"to break even (currently GBP {customer_ltv:.2f})."
    )
else:
    st.success(
        f"At these assumptions the incentive is profitable "
        f"(break-even LTV is GBP {profit.breakeven_ltv:.2f})."
    )
