# Terraform AWS Starter (`infra/terraform`)

This directory contains the starter Infrastructure-as-Code blueprint for deploying `courierflow-api` on AWS in **Month 4** of the engineering roadmap:

- Private **ECR** repository with image scanning on push and immutable tags
- **CloudWatch Log Group** with 30-day retention
- **IAM execution role** scoped for ECS Fargate task startup

> **Status:** Starter blueprint only (not yet applied to a live AWS account). VPC/subnet networking, RDS PostgreSQL 16, ALB, and Secrets Manager wiring will be added during the Month 4 AWS deployment milestone.
