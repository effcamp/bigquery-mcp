-- Wallet Balance Reconciliation
-- Compare calculated balances from transaction history with reported wallet balances

WITH transaction_sums AS (
    SELECT
        wallet_id,
        SUM(
            CASE
                WHEN transaction_type = 'CREDIT' THEN amount
                ELSE -amount
            END
        ) AS calculated_balance
    FROM `{project_id}.{dataset}.wallet_transactions`
    WHERE
        transaction_date <= @as_of_date
        AND (@wallet_type = 'all' OR wallet_type = @wallet_type)
    GROUP BY wallet_id
),

current_balances AS (
    SELECT
        wallet_id,
        wallet_type,
        balance AS reported_balance,
        last_transaction_date
    FROM `{project_id}.{dataset}.wallets`
    WHERE (@wallet_type = 'all' OR wallet_type = @wallet_type)
)

SELECT
    c.wallet_id,
    c.wallet_type,
    c.reported_balance,
    c.last_transaction_date,
    COALESCE(t.calculated_balance, 0) AS calculated_balance,
    (c.reported_balance - COALESCE(t.calculated_balance, 0)) AS discrepancy
FROM current_balances c
LEFT JOIN transaction_sums t
    ON c.wallet_id = t.wallet_id
WHERE c.reported_balance != COALESCE(t.calculated_balance, 0)
ORDER BY ABS(c.reported_balance - COALESCE(t.calculated_balance, 0)) DESC
