-- Transaction Reconciliation
-- Match internal transactions with external payment processor records

WITH internal_txns AS (
    SELECT
        transaction_id,
        external_transaction_id,
        amount,
        transaction_date,
        status,
        payment_processor
    FROM `{project_id}.{dataset}.internal_transactions`
    WHERE
        transaction_date BETWEEN @start_date AND @end_date
        AND (
            @payment_processor = 'all' OR payment_processor = @payment_processor
        )
),

external_txns AS (
    SELECT
        external_id,
        amount AS external_amount,
        processed_date,
        status AS external_status,
        processor
    FROM `{project_id}.{dataset}.external_processor_transactions`
    WHERE
        processed_date BETWEEN @start_date AND @end_date
        AND (@payment_processor = 'all' OR processor = @payment_processor)
)

SELECT
    i.amount AS internal_amount,
    e.external_amount,
    i.transaction_date,
    e.processed_date,
    i.status AS internal_status,
    e.external_status,
    i.payment_processor,
    COALESCE(i.transaction_id, 'MISSING') AS internal_transaction_id,
    COALESCE(e.external_id, i.external_transaction_id)
        AS external_transaction_id,
    CASE
        WHEN i.transaction_id IS NULL THEN 'MISSING_INTERNAL'
        WHEN e.external_id IS NULL THEN 'MISSING_EXTERNAL'
        WHEN i.amount != e.external_amount THEN 'AMOUNT_MISMATCH'
        WHEN i.status != e.external_status THEN 'STATUS_MISMATCH'
        ELSE 'MATCHED'
    END AS reconciliation_status
FROM internal_txns i
FULL OUTER JOIN external_txns e
    ON i.external_transaction_id = e.external_id
WHERE
    i.transaction_id IS NULL
    OR e.external_id IS NULL
    OR i.amount != e.external_amount
    OR i.status != e.external_status
ORDER BY i.transaction_date DESC, reconciliation_status ASC
