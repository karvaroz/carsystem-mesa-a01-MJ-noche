variable "arn_alb" {
  description = "ARN del ALB interno que sirve /api/* como origen VPC."
  type        = string
}

variable "dns_alb" {
  description = "Nombre DNS del ALB interno (dominio del origen VPC)."
  type        = string
}

variable "sg_alb_id" {
  description = "Grupo de seguridad del ALB; recibe la entrada del origen VPC de CloudFront."
  type        = string
}

variable "vpc_id" {
  description = "ID de la VPC donde CloudFront crea su grupo de seguridad administrado."
  type        = string
}
