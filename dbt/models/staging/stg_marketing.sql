SELECT
    payload ->> 'campaign_id' AS campaign_id,
    (payload ->> 'date')::date AS campaign_date,
    payload ->> 'channel' AS channel,
    (payload ->> 'spend')::numeric(12, 2) AS spend,
    (payload ->> 'impressions')::bigint AS impressions,
    (payload ->> 'clicks')::bigint AS clicks,
    (payload ->> 'conversions')::bigint AS conversions,
    concat(payload ->> 'campaign_id', ':', payload ->> 'date') AS marketing_key
FROM {{ source('opspulse', 'source_records') }}
WHERE source_name = 'marketing'
