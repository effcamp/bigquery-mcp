-- Monthly Revenue by Category
-- Aggregate revenue metrics by product category and month

SELECT
    product_category,
    DATE_TRUNC(transaction_date, MONTH) AS month,
    COUNT(DISTINCT transaction_id) AS transaction_count,
    COUNT(DISTINCT customer_id) AS unique_customers,
    SUM(amount) AS total_revenue,
    AVG(amount) AS average_transaction_value,
    SUM(amount)
    / SUM(SUM(amount))
        OVER (PARTITION BY DATE_TRUNC(transaction_date, MONTH))
        AS revenue_share_pct
FROM `{project_id}.{dataset}.transactions`
WHERE
    DATE_TRUNC(transaction_date, MONTH) BETWEEN @start_month AND @end_month
    AND status = 'SUCCESS'
GROUP BY month, product_category
ORDER BY month DESC, total_revenue DESC
