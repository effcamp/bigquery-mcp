-- Account Balance Reconciliation
-- Compare internal account balances with external records to identify discrepancies

WITH internal_balances AS (
    SELECT
        account_id,
        account_name,
        SUM(amount) AS internal_balance,
        MAX(updated_at) AS last_updated
    FROM `{project_id}.{dataset}.internal_accounts`
    WHERE date BETWEEN @start_date AND @end_date
    GROUP BY account_id, account_name
),

external_balances AS (
    SELECT
        account_id,
        SUM(balance) AS external_balance
    FROM `{project_id}.{dataset}.external_balance_snapshots`
    WHERE snapshot_date BETWEEN @start_date AND @end_date
    GROUP BY account_id
)

SELECT
    i.account_id,
    i.account_name,
    i.internal_balance,
    i.last_updated,
    COALESCE(e.external_balance, 0) AS external_balance,
    (i.internal_balance - COALESCE(e.external_balance, 0)) AS discrepancy
FROM internal_balances i
LEFT JOIN external_balances e
    ON i.account_id = e.account_id
WHERE
    ABS(i.internal_balance - COALESCE(e.external_balance, 0))
    >= @min_discrepancy
ORDER BY ABS(i.internal_balance - COALESCE(e.external_balance, 0)) DESC
