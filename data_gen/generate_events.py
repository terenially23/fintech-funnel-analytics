"""
Synthetic event-log generator for a neobank sign-up funnel.

Simulates users moving through: app_install -> signup_started -> kyc_submitted
-> kyc_approved -> first_topup -> first_transaction, with realistic drop-off
at each step. Half of users (randomised) are offered a "fee-free first month"
incentive at the KYC stage, so the dataset supports an A/B conversion analysis.

Output: data/events.csv (one row per user-step event) and data/users.csv
(one row per user, with treatment flag and signup cohort week).
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

N_USERS = 20_000
START_DATE = datetime(2025, 1, 6)  # a Monday
N_WEEKS = 12

FUNNEL_STEPS = [
    "app_install",
    "signup_started",
    "kyc_submitted",
    "kyc_approved",
    "first_topup",
    "first_transaction",
]

COUNTRIES = ["UK", "PL", "ES", "PT", "AE"]
COUNTRY_WEIGHTS = [0.45, 0.20, 0.15, 0.10, 0.10]

# Base per-step conversion probability (control group)
BASE_STEP_CONVERSION = {
    "app_install": 1.0,          # everyone in the dataset installed
    "signup_started": 0.72,
    "kyc_submitted": 0.68,
    "kyc_approved": 0.85,
    "first_topup": 0.55,
    "first_transaction": 0.80,
}

# Incentive (fee-free first month) is offered right after kyc_approved.
# It lifts the first_topup conversion rate for the treatment group.
INCENTIVE_UPLIFT = 0.09  # +9 percentage points on first_topup conversion


def make_users():
    users = []
    for uid in range(1, N_USERS + 1):
        week = random.randint(0, N_WEEKS - 1)
        signup_date = START_DATE + timedelta(weeks=week, days=random.randint(0, 6))
        country = random.choices(COUNTRIES, weights=COUNTRY_WEIGHTS, k=1)[0]
        treatment = random.random() < 0.5
        users.append(
            {
                "user_id": uid,
                "signup_week": week,
                "signup_date": signup_date.date().isoformat(),
                "country": country,
                "treatment_group": "incentive" if treatment else "control",
            }
        )
    return users


def simulate_funnel(user, events):
    ts = datetime.fromisoformat(user["signup_date"])
    reached_step = {}

    def emit(step, delta_hours):
        nonlocal ts
        ts = ts + timedelta(hours=delta_hours)
        events.append(
            {
                "user_id": user["user_id"],
                "step": step,
                "event_ts": ts.isoformat(),
            }
        )
        reached_step[step] = True

    # app_install always happens (t=0)
    emit("app_install", 0)

    for step in FUNNEL_STEPS[1:]:
        p = BASE_STEP_CONVERSION[step]

        if step == "first_topup" and user["treatment_group"] == "incentive":
            p = min(p + INCENTIVE_UPLIFT, 0.99)

        if random.random() < p:
            emit(step, delta_hours=random.uniform(1, 72))
        else:
            break  # drop-off, no further steps recorded

    return reached_step


def main():
    users = make_users()
    events = []

    for user in users:
        simulate_funnel(user, events)

    users_path = DATA_DIR / "users.csv"
    events_path = DATA_DIR / "events.csv"

    with users_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(users[0].keys()))
        writer.writeheader()
        writer.writerows(users)

    with events_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["user_id", "step", "event_ts"])
        writer.writeheader()
        writer.writerows(events)

    print(f"Wrote {len(users):,} users to {users_path}")
    print(f"Wrote {len(events):,} events to {events_path}")


if __name__ == "__main__":
    main()
