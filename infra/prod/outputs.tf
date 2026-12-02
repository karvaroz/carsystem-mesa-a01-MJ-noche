output "vpc_id" {
  description = "ID de la VPC."
  value       = module.red.vpc_id
}

output "subredes_app" {
  description = "IDs de las subredes de aplicación."
  value       = module.red.subredes_app
}

output "subredes_datos" {
  description = "IDs de las subredes de datos."
  value       = module.red.subredes_datos
}
