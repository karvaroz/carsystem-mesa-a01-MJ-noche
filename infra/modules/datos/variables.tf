variable "vpc_id" {
  description = "ID de la VPC."
  type        = string
}

variable "subredes_datos" {
  description = "IDs de las subredes privadas de datos (una por zona)."
  type        = list(string)
}

variable "sg_app_id" {
  description = "Grupo de seguridad de los servidores de la API: es el único que puede entrar al puerto 5432."
  type        = string
}

variable "proteccion_borrado" {
  description = "Protección contra borrado de RDS (deletion_protection)."
  type        = bool
  default     = true
}

variable "multi_az" {
  description = "Activa RDS en dos zonas (diseño §9)."
  type        = bool
  default     = false
}

variable "zona" {
  description = "Zona de RDS cuando no es multi-AZ."
  type        = string
  default     = "us-east-2a"
}

variable "dias_respaldo" {
  description = "Días de respaldos automáticos de RDS. El plan gratuito de AWS rechaza 7 (FreeTierRestrictionError); con plan pagado use 7 (diseño §5.6)."
  type        = number
  default     = 1
}
