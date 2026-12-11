# AWS Deployment Guide

## Suggested AWS mapping

| Capability | AWS target |
|---|---|
| Frontend | S3 static hosting behind CloudFront; use HTTPS and a custom domain if available. |
| API / stream processor / Airflow | ECR images deployed as ECS/Fargate services. Start with one task per component for a capstone; scale independently when needed. |
| Transactional and analytical Postgres | RDS for PostgreSQL, private subnet, encrypted storage, automated backups. |
| Bronze lake | S3 bucket with encryption, blocked public access, lifecycle policies, and versioning/Object Lock if retention policy requires it. |
| Kafka-compatible broker | MSK for managed Kafka in a production design. A single Redpanda ECS task can be a lower-cost demonstration bridge but is not highly available. |
| Secrets | Secrets Manager for DB credentials, JWT signing key, and Slack webhook. Inject through task definitions; never bake them into images. |
| Monitoring | CloudWatch logs/metrics/alarms for API health, consumer lag, task restarts, RDS pressure, pipeline failures, and alert dispatch failures. |
| CI/CD | GitHub Actions with AWS IAM OIDC federation; build/push to ECR and update ECS services without long-lived AWS access keys. |

The local S3 archiver exports new Bronze partitions using database watermarks and content-addressed JSONL files. Set `S3_BRONZE_BUCKET` and `S3_BRONZE_PREFIX` in the Airflow worker environment and grant its task role only `s3:PutObject` to the required prefix. The archive task must reach Postgres and S3. Configure bucket lifecycle expiration to match the assignment's retention policy.

## Deployment sequence

1. Select an AWS region and set a budget alarm. Create a VPC, security groups, private RDS subnet group, encrypted RDS instance, and a private S3 bucket with public access blocked.
2. Create ECR repositories for backend, Airflow, and frontend. Store runtime secrets in Secrets Manager and create least-privilege ECS task roles.
3. Configure GitHub environment `production` with secret `AWS_DEPLOY_ROLE_ARN` and variables `AWS_REGION`, `ECR_REPOSITORY`, `AIRFLOW_ECR_REPOSITORY`, `ECS_CLUSTER`, `ECS_SERVICE`, `STREAM_ECS_SERVICE`, `AIRFLOW_SCHEDULER_SERVICE`, `AIRFLOW_WEBSERVER_SERVICE`, `FRONTEND_BUCKET`, `CLOUDFRONT_DISTRIBUTION_ID`, and `VITE_API_BASE_URL`. Pre-create ECS services whose task definitions point at their respective ECR `:latest` tags. The manual `.github/workflows/deploy-aws.yml` workflow uses OIDC, builds/pushes API and Airflow images, forces ECS rollouts, and publishes the frontend to S3/CloudFront.
4. Deploy the Postgres schema, then run the source generator/loader and dbt build as a one-off ECS task. Run Airflow webserver and scheduler as separate services using the RDS metadata database.
5. Deploy the stream processor and a Kafka-compatible broker. For an MSK SCRAM cluster, configure `KAFKA_SECURITY_PROTOCOL=SASL_SSL`, `KAFKA_SASL_MECHANISM=SCRAM-SHA-512`, and the username/password from Secrets Manager. For a production environment, configure topic replication, retention, private connectivity, and consumer lag alarms. Do not treat a single Redpanda task as durable production streaming.
6. Publish the React build to S3 and invalidate CloudFront. Route the API through HTTPS and set `CORS_ORIGINS` to the exact frontend origin.
7. Test login/RBAC, load, duplicate redelivery, late events, forecasts, all four rules, Slack delivery logs, and the recovery/replay procedure before presenting a live URL.

Starter ECS task-definition templates and an S3 write policy are in `deploy/aws/`. Replace every `<...>` placeholder, create the referenced IAM roles/secrets/log group, and register the task definitions. The Airflow scheduler task role needs the S3 write policy and Postgres access; provide a matching webserver task definition by changing the command to `webserver` and exposing port 8080. These are templates rather than a complete account-specific CloudFormation stack.

No AWS deployment is claimed from this workspace: AWS credentials and an account were not provided. Perform deployment in the target account and verify the resulting endpoints and alarms before describing it as deployed.

## Cost planning

Illustrative low-traffic estimates for a US region, 730 hours/month, one task per component, minimal storage, and no significant data transfer. These are planning ranges, not a quote; prices vary by region, date, architecture, logs, backups, and uptime. Confirm with the AWS Pricing Calculator before provisioning.

| Component | Demo-oriented monthly range |
|---|---:|
| API and small stream processor on ECS/Fargate | $20–$50 |
| Single small Redpanda task for a non-HA demonstration | $15–$40 |
| Small RDS PostgreSQL instance and 20–50 GB storage | $20–$50 |
| Airflow webserver + scheduler on small ECS tasks | $25–$70 |
| S3, ECR, CloudFront, and modest CloudWatch usage | $3–$20 |
| Networking and data transfer | $0–$60+ |
| **Indicative demo total** | **about $83–$290+/month** |

An always-on NAT Gateway can add tens of dollars per month before data processing. Public-IP ECS tasks with tightly scoped security groups can lower a temporary demo bill, but are not the preferred production network design. A production-grade managed setup using MSK and MWAA can add several hundred dollars per month or more; use managed services when reliability/operational burden justifies the cost. Stop or delete demo resources after use and verify that ECR, snapshots, NAT, load balancers, and logs are not left accruing charges.

## Security checklist

- Restrict RDS and broker ingress to application security groups; do not expose Postgres/Kafka to the public internet.
- Use TLS for public traffic and managed service connections; enable encryption at rest.
- Use Secrets Manager task references and IAM roles; no `.env`, private keys, webhook URLs, or AWS credentials in GitHub.
- Use short-lived OIDC credentials in CI and least-privilege deployment roles.
- Set CORS to the deployed frontend origin; rotate JWT and Slack secrets.
- Add retention, backup/restore, access logging, and alerting policies before production use.
