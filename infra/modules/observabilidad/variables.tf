variable "correo_alertas" {
  description = "Correo que recibe las alertas y los avisos del presupuesto."
  type        = string
}

variable "sufijo_arn_alb" {
  description = "Sufijo del ARN del ALB (dimensión LoadBalancer)."
  type        = string
}

variable "sufijo_arn_grupo_destino" {
  description = "Sufijo del ARN del target group (dimensión TargetGroup)."
  type        = string
}

variable "nombre_asg" {
  description = "Nombre del Auto Scaling group (dimensión de las alarmas de EC2)."
  type        = string
}

variable "identificador_rds" {
  description = "Identificador de la instancia RDS."
  type        = string
}

variable "limite_presupuesto_usd" {
  description = "Presupuesto mensual en USD."
  type        = number
  default     = 100
}
