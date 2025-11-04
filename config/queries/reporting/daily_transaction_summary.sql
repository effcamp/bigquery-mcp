-- Daily Transaction Summary
-- Aggregate transaction metrics by payment processor and type for a specific day

SELECT
    payment_processor,
    transaction_type,
    DATE(transaction_timestamp) AS transaction_date,
    COUNT(*) AS transaction_count,
    SUM(amount) AS total_amount,
    AVG(amount) AS average_amount,
    MIN(amount) AS min_amount,
    MAX(amount) AS max_amount,
    COUNTIF(status = 'SUCCESS') AS successful_count,
    COUNTIF(status = 'FAILED') AS failed_count,
    COUNTIF(status = 'PENDING') AS pending_count,
    ROUND(COUNTIF(status = 'SUCCESS') / COUNT(*) * 100, 2) AS success_rate_pct
FROM `{project_id}.{dataset}.transactions`
WHERE DATE(transaction_timestamp) = @report_date
GROUP BY transaction_date, payment_processor, transaction_type
ORDER BY payment_processor, transaction_type
