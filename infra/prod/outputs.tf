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

output "endpoint_rds" {
  description = "Nombre DNS de la base de datos (sin puerto)."
  value       = module.datos.endpoint_rds
}

output "arn_secreto_maestro_rds" {
  description = "ARN del secreto del usuario maestro de RDS en Secrets Manager."
  value       = module.datos.arn_secreto_maestro_rds
}

output "url_ecr" {
  description = "URL del repositorio ECR de la API."
  value       = module.backend.url_ecr
}

output "nombre_asg" {
  description = "Nombre del Auto Scaling group."
  value       = module.backend.nombre_asg
}

output "arn_alb" {
  description = "ARN del ALB interno."
  value       = module.backend.arn_alb
}

output "arn_listener_alb" {
  description = "ARN del listener del ALB."
  value       = module.backend.arn_listener_alb
}

output "sg_alb_id" {
  description = "Grupo de seguridad del ALB."
  value       = module.backend.sg_alb_id
}

output "grupo_logs" {
  description = "Grupo de CloudWatch Logs de la API."
  value       = module.backend.grupo_logs
}

output "dominio_cloudfront" {
  description = "Dominio público de la aplicación."
  value       = module.frontend.dominio_cloudfront
}

output "id_distribucion" {
  description = "ID de la distribución de CloudFront."
  value       = module.frontend.id_distribucion
}

output "bucket_frontend" {
  description = "Bucket S3 del frontend."
  value       = module.frontend.bucket_frontend
}

output "arn_rol_despliegue" {
  description = "ARN del rol OIDC de despliegue (lo asumen los jobs de CI)."
  value       = module.cicd.arn_rol_despliegue
}

output "topico_alertas" {
  description = "ARN del tópico SNS de alertas."
  value       = module.observabilidad.topico_alertas
}

output "bucket_imagenes" {
  description = "Bucket S3 de las fotos."
  value       = module.imagenes.bucket
}
