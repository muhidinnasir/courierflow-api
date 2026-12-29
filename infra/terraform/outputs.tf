output "ecr_repository_url" {
  description = "ECR repository URL for pushing API container images."
  value       = aws_ecr_repository.api.repository_url
}

output "cloudwatch_log_group_name" {
  description = "CloudWatch log group receiving structured JSON API logs."
  value       = aws_cloudwatch_log_group.api.name
}

output "ecs_execution_role_arn" {
  description = "IAM execution role ARN for ECS Fargate tasks."
  value       = aws_iam_role.ecs_execution.arn
}

output "ecs_cluster_arn" {
  description = "ECS cluster ARN hosting CourierFlow API tasks."
  value       = aws_ecs_cluster.main.arn
}

output "jwt_secret_arn" {
  description = "Secrets Manager ARN storing JWT_SECRET_KEY (value populated manually)."
  value       = aws_secretsmanager_secret.jwt_secret.arn
}
