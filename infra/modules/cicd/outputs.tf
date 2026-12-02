output "arn_rol_despliegue" {
  description = "ARN del rol que asumen los jobs de despliegue de GitHub Actions."
  value       = aws_iam_role.despliegue.arn
}
