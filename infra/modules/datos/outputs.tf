output "endpoint_rds" {
  description = "Nombre DNS de la base (sin puerto), para armar DATABASE_URL fuera de Terraform."
  value       = aws_db_instance.this.address
}

output "arn_secreto_maestro_rds" {
  description = "ARN del secreto de Secrets Manager con la contraseña del usuario maestro."
  value       = aws_db_instance.this.master_user_secret[0].secret_arn
}

output "identificador_rds" {
  description = "Identificador de la instancia RDS (dimensión DBInstanceIdentifier de CloudWatch)."
  value       = aws_db_instance.this.identifier
}
