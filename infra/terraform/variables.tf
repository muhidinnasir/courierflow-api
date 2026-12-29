variable "project_name" {
  description = "Short project identifier used for naming AWS resources."
  type        = string
  default     = "courierflow"
}

variable "environment" {
  description = "Deployment environment (staging or production)."
  type        = string
  default     = "staging"
}

variable "aws_region" {
  description = "AWS region for infrastructure resources."
  type        = string
  default     = "eu-central-1"
}

variable "monthly_budget_usd" {
  description = "Monthly cost ceiling for AWS Budgets alerting."
  type        = number
  default     = 50
}

variable "alert_emails" {
  description = "Email addresses notified when monthly spend exceeds 80% of budget."
  type        = list(string)
  default     = ["alerts@example.com"]
}
