# Terraform AWS Blueprint (`infra/terraform`)

Infrastructure-as-Code blueprint for deploying `courierflow-api` on AWS:

- Private **ECR** repository with immutable tags & image scanning on push
- **ECS Fargate cluster** with Container Insights & IAM execution role
- **Secrets Manager** placeholder for `JWT_SECRET_KEY` (value populated out-of-band)
- **CloudWatch Log Group** (30-day retention) & CPU utilization alarm
- **AWS Budgets** monthly cost alert (80% threshold)

> **Status:** Validated statically in GitHub Actions (`terraform fmt -check` + `terraform validate`). Not yet applied to a live AWS account — see [`docs/runbook.md`](../../docs/runbook.md) for deployment steps and estimated monthly cost.
