-- Customer Lifetime Value Report
-- Calculate LTV metrics for customers with tenure and spending patterns

SELECT
    customer_id,
    customer_email,
    customer_name,
    COUNT(DISTINCT transaction_id) AS transaction_count,
    SUM(amount) AS lifetime_value,
    AVG(amount) AS average_order_value,
    MIN(transaction_date) AS first_transaction_date,
    MAX(transaction_date) AS last_transaction_date,
    DATE_DIFF(MAX(transaction_date), MIN(transaction_date), DAY)
        AS customer_tenure_days,
    ROUND(
        SUM(amount)
        / NULLIF(
            DATE_DIFF(MAX(transaction_date), MIN(transaction_date), DAY), 0
        ),
        2
    ) AS avg_daily_value
FROM `{project_id}.{dataset}.transactions`
WHERE status = 'SUCCESS'
GROUP BY customer_id, customer_email, customer_name
HAVING COUNT(DISTINCT transaction_id) >= @min_transaction_count
ORDER BY lifetime_value DESC
LIMIT @top_n
