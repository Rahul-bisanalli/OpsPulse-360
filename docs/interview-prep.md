# OpsPulse 360 Interview Preparation

## 1. Why did you choose a star schema?

The business questions are mostly aggregations across orders, products, customers, warehouses, and dates. A star schema makes the grain explicit, keeps shared dimensions consistent, and gives analysts and APIs predictable joins. The facts retain measurable events while dimensions hold descriptive attributes. For this capstone, the simpler query paths are more valuable than a deeply normalized reporting model.

## 2. How would you handle duplicate streaming events?

Every event has a stable `event_id`. The consumer writes it to `bronze.events`, whose primary key enforces deduplication in the database. The database transaction commits before the Kafka offset; if the process crashes before committing the offset, the replay hits the unique key and does not increment metrics again. Production should monitor duplicate rates and define retention for dedupe keys.

## 3. What happens if Kafka is unavailable?

The producer receives delivery errors and must retry or retain a local/source outbox rather than silently dropping events. The consumer does not advance offsets when storage processing fails. Once the broker recovers, Kafka replays retained events; database idempotency makes replay safe. Production would configure replication, retention, alerting, and a tested dead-letter/replay process.

## 4. How would you process 10 million events per day?

That averages roughly 116 events/second, with peak traffic likely much higher. Partition topics by a stable business key, increase consumer partitions and instances, batch database writes, use connection pooling and bulk inserts, and monitor consumer lag and end-to-end latency. Benchmark the actual event-size and peak profile before choosing partition count or moving to Spark/Flink.

## 5. How would you handle schema evolution?

Events include `schema_version`; producers should make additive, backward-compatible changes first. Validate envelopes at ingestion, retain raw payloads, and version Silver models. For breaking changes, introduce a new version/topic or explicit migration window, backfill from Bronze, and test old/new consumers before switching. Unknown versions should be quarantined and surfaced rather than silently coerced.

## 6. How would you optimize warehouse/cloud cost?

Use the local-first stack for development, keep synthetic data bounded, avoid unnecessary always-on managed Kafka/Airflow for a student demo, and set budgets/alerts. In production, partition raw objects by ingestion date/domain, apply S3 lifecycle rules, right-size RDS and tasks, use incremental dbt models where scale warrants them, cap logs/retention, and evaluate MSK/MWAA cost against operational value.

## 7. How did you validate the accuracy of your KPIs?

Define each metric and its grain once, reconcile Gold aggregates to source records on controlled fixtures, and test edge cases such as cancelled orders, failed payments, zero denominators, and late/duplicate events. Compare API totals to direct SQL and include dbt uniqueness, null, relationship, and custom domain tests. The synthetic generator uses a fixed seed so expected results can be reproduced.

## 8. How do you prevent bad data from reaching the analytical layer?

Validate the event envelope and required fields at ingestion; preserve raw payloads in Bronze; type-cast and standardize in staging; deduplicate by natural/event keys; and fail dbt tests for invalid values, duplicates, nulls, and broken references. Expose pipeline failures and quality status, and keep invalid records inspectable for repair/replay rather than dropping them silently.

## 9. Why did you choose your anomaly-detection method?

A trailing baseline and z-score are transparent, easy to validate, and appropriate for explaining a capstone result. They provide a useful benchmark before introducing more complex models. The detected warehouse/category groups are diagnostic drivers, not causal proof. Production selection should be evaluated by precision/recall, seasonality, alert fatigue, and business cost of misses.

## 10. How would you monitor this application in production?

Track API latency/error rate, authentication failures, database connection/CPU/storage, Kafka consumer lag and delivery failures, Airflow task outcomes/duration, dbt test failures, forecast/anomaly freshness, Slack send outcomes, and alert acknowledgment time. Emit structured logs and metrics, define SLOs and actionable alarms, and rehearse dependency outage and replay scenarios.

## 11. What would you change if the business expanded from one region to 20 countries?

Add explicit currency, locale, timezone, tax, and legal-entity dimensions; standardize event timestamps in UTC while preserving source timezone; partition and govern data by region; account for residency/PII rules; use regional ingestion and broker capacity; localize dashboards; and validate currency conversion and cross-region KPI definitions. Revisit warehouse partitioning, orchestration concurrency, and disaster recovery.
