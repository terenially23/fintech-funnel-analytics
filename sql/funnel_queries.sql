-- Funnel & conversion queries against the events/users tables (DuckDB dialect).
-- Assumes `users` and `events` tables have been loaded (see analysis/funnel_analysis.py).

-- 1. Overall step counts and drop-off rate, in funnel order
WITH step_order AS (
    SELECT * FROM (VALUES
        ('app_install', 1),
        ('signup_started', 2),
        ('kyc_submitted', 3),
        ('kyc_approved', 4),
        ('first_topup', 5),
        ('first_transaction', 6)
    ) AS t(step, step_no)
),
step_counts AS (
    SELECT s.step, s.step_no, COUNT(DISTINCT e.user_id) AS users_reached
    FROM step_order s
    LEFT JOIN events e ON e.step = s.step
    GROUP BY s.step, s.step_no
)
SELECT
    step,
    users_reached,
    ROUND(100.0 * users_reached / MAX(users_reached) OVER (), 2) AS pct_of_top_of_funnel,
    ROUND(
        100.0 * users_reached / NULLIF(LAG(users_reached) OVER (ORDER BY step_no), 0),
        2
    ) AS pct_conversion_from_prev_step
FROM step_counts
ORDER BY step_no;

-- 2. Weekly cohort conversion to first_transaction
SELECT
    u.signup_week,
    COUNT(DISTINCT u.user_id) AS cohort_size,
    COUNT(DISTINCT CASE WHEN e.step = 'first_transaction' THEN e.user_id END) AS converted,
    ROUND(
        100.0 * COUNT(DISTINCT CASE WHEN e.step = 'first_transaction' THEN e.user_id END)
        / COUNT(DISTINCT u.user_id),
        2
    ) AS conversion_rate_pct
FROM users u
LEFT JOIN events e ON e.user_id = u.user_id
GROUP BY u.signup_week
ORDER BY u.signup_week;

-- 3. A/B test: incentive vs control conversion at first_topup
SELECT
    u.treatment_group,
    COUNT(DISTINCT u.user_id) AS users_reaching_kyc_approved,
    COUNT(DISTINCT CASE WHEN e.step = 'first_topup' THEN e.user_id END) AS converted_to_topup,
    ROUND(
        100.0 * COUNT(DISTINCT CASE WHEN e.step = 'first_topup' THEN e.user_id END)
        / COUNT(DISTINCT u.user_id),
        2
    ) AS conversion_rate_pct
FROM users u
JOIN events kyc ON kyc.user_id = u.user_id AND kyc.step = 'kyc_approved'
LEFT JOIN events e ON e.user_id = u.user_id AND e.step = 'first_topup'
GROUP BY u.treatment_group;

-- 4. Conversion rate by country (top-of-funnel to first_transaction)
SELECT
    u.country,
    COUNT(DISTINCT u.user_id) AS cohort_size,
    COUNT(DISTINCT CASE WHEN e.step = 'first_transaction' THEN e.user_id END) AS converted,
    ROUND(
        100.0 * COUNT(DISTINCT CASE WHEN e.step = 'first_transaction' THEN e.user_id END)
        / COUNT(DISTINCT u.user_id),
        2
    ) AS conversion_rate_pct
FROM users u
LEFT JOIN events e ON e.user_id = u.user_id
GROUP BY u.country
ORDER BY conversion_rate_pct DESC;
