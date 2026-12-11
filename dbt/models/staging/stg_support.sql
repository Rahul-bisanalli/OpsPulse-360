SELECT
    payload ->> 'ticket_id' AS ticket_id,
    payload ->> 'customer_id' AS customer_id,
    payload ->> 'order_id' AS order_id,
    lower(payload ->> 'issue_type') AS issue_type,
    lower(payload ->> 'priority') AS priority,
    (payload ->> 'created_at')::timestamptz AS created_at,
    nullif(payload ->> 'resolved_at', '')::timestamptz AS resolved_at
FROM {{ source('opspulse', 'source_records') }}
WHERE source_name = 'support'
