variable "region" {
  description = "Región de AWS. La SCP de la organización solo permite us-east-2."
  type        = string
  default     = "us-east-2"
}

variable "proteccion_borrado" {
  description = "Protección contra borrado de RDS (deletion_protection)."
  type        = bool
  default     = true
}

variable "asg_min" {
  description = "Mínimo de servidores del Auto Scaling group."
  type        = number
  default     = 1
}

variable "asg_deseado" {
  description = "Servidores deseados del Auto Scaling group."
  type        = number
  default     = 1
}

variable "asg_max" {
  description = "Máximo de servidores del Auto Scaling group."
  type        = number
  default     = 2
}

variable "rds_multi_az" {
  description = "Activa RDS en dos zonas (alta disponibilidad, diseño §9)."
  type        = bool
  default     = false
}

variable "correo_alertas" {
  description = "Correo que recibe las alertas. Se define solo en terraform.tfvars (no versionado)."
  type        = string
}

variable "repo_github" {
  description = "Repositorio de GitHub autorizado por OIDC, tal como aparece en el sub del token. El repositorio usa sujetos inmutables (owner@id/repo@id: GET repos/<repo>/actions/oidc/customization/sub). Los números no cambian, pero el nombre sí: si se renombra el dueño o el repositorio, hay que actualizar este valor y aplicar Terraform, o AWS rechaza Desplegar."
  type        = string
  default     = "karvaroz@72476418/carsystem-mesa-a01-MJ-noche@1480078606"
}

variable "rds_dias_respaldo" {
  description = "Días de respaldos automáticos de RDS (1 en el plan gratuito de AWS; 7 con plan pagado)."
  type        = number
  default     = 1
}
