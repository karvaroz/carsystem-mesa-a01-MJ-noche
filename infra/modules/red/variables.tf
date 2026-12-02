variable "cidr_vpc" {
  description = "Bloque CIDR de la VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "zonas" {
  description = "Zonas de disponibilidad (dos). La SCP de la organización solo permite us-east-2."
  type        = list(string)
  default     = ["us-east-2a", "us-east-2b"]
}

variable "cidr_subredes_publicas" {
  description = "CIDR de las subredes públicas, una por zona."
  type        = list(string)
  default     = ["10.20.0.0/24", "10.20.1.0/24"]
}

variable "cidr_subredes_app" {
  description = "CIDR de las subredes privadas de aplicación, una por zona."
  type        = list(string)
  default     = ["10.20.10.0/24", "10.20.11.0/24"]
}

variable "cidr_subredes_datos" {
  description = "CIDR de las subredes privadas de datos, una por zona."
  type        = list(string)
  default     = ["10.20.20.0/24", "10.20.21.0/24"]
}

variable "region" {
  description = "Región de AWS (para el nombre del servicio del endpoint de S3)."
  type        = string
  default     = "us-east-2"
}
