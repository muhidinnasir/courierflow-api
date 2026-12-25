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
