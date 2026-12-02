variable "repo_github" {
  description = "Repositorio de GitHub autorizado a asumir el rol, como aparece en el sub del token OIDC (owner@id/repo@id con sujetos inmutables)."
  type        = string
}

variable "arn_ecr" {
  description = "ARN del repositorio ECR de la API."
  type        = string
}

variable "arn_parametro_imagen" {
  description = "ARN del parámetro SSM de la etiqueta de imagen."
  type        = string
}

variable "arn_bucket_frontend" {
  description = "ARN del bucket S3 del frontend."
  type        = string
}

variable "arn_distribucion" {
  description = "ARN de la distribución de CloudFront."
  type        = string
}

variable "arn_asg" {
  description = "ARN del Auto Scaling group."
  type        = string
}
