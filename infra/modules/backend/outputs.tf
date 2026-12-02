output "url_ecr" {
  description = "URL del repositorio ECR de la imagen de la API."
  value       = aws_ecr_repository.api.repository_url
}

output "nombre_asg" {
  description = "Nombre del Auto Scaling group."
  value       = aws_autoscaling_group.api.name
}

output "arn_alb" {
  description = "ARN del balanceador interno."
  value       = aws_lb.this.arn
}

output "dns_alb" {
  description = "Nombre DNS del balanceador interno."
  value       = aws_lb.this.dns_name
}

output "arn_listener_alb" {
  description = "ARN del listener HTTP 80 del balanceador."
  value       = aws_lb_listener.http.arn
}

output "sg_alb_id" {
  description = "Grupo de seguridad del ALB. Sin reglas de entrada: la tarea 7 agrega la de CloudFront (origen VPC)."
  value       = aws_security_group.alb.id
}

output "sg_app_id" {
  description = "Grupo de seguridad de los servidores de la API (lo usa RDS)."
  value       = aws_security_group.app.id
}

output "grupo_logs" {
  description = "Nombre del grupo de CloudWatch Logs de la API."
  value       = aws_cloudwatch_log_group.api.name
}

output "arn_ecr" {
  description = "ARN del repositorio ECR de la API."
  value       = aws_ecr_repository.api.arn
}

output "arn_asg" {
  description = "ARN del Auto Scaling group."
  value       = aws_autoscaling_group.api.arn
}

output "sufijo_arn_alb" {
  description = "Sufijo del ARN del ALB (dimensión LoadBalancer de CloudWatch)."
  value       = aws_lb.this.arn_suffix
}

output "sufijo_arn_grupo_destino" {
  description = "Sufijo del ARN del target group (dimensión TargetGroup de CloudWatch)."
  value       = aws_lb_target_group.api.arn_suffix
}

output "arn_parametro_imagen" {
  description = "ARN del parámetro SSM con la etiqueta de la imagen (/carsystem/prod/app/imagen)."
  value       = aws_ssm_parameter.imagen.arn
}

output "rol_api" {
  description = "Nombre del rol IAM de los servidores de la API."
  value       = aws_iam_role.instancia.name
}
