variable "region" {
  description = "Región de AWS."
  type        = string
  default     = "us-east-2"
}

variable "vpc_id" {
  description = "ID de la VPC."
  type        = string
}

variable "subredes_app" {
  description = "IDs de las subredes privadas de aplicación (ALB y servidores)."
  type        = list(string)
}

variable "cidr_subredes_app" {
  description = "CIDR de las subredes de aplicación; son las únicas redes de confianza (REDES_PROXY)."
  type        = list(string)
}

variable "app_url" {
  description = "URL pública de la aplicación (dominio de CloudFront); arma los enlaces de los correos."
  type        = string
}

variable "tipo_instancia" {
  description = "Tipo de instancia EC2."
  type        = string
  default     = "t3.micro"
}

variable "asg_min" {
  description = "Mínimo de servidores."
  type        = number
  default     = 1
}

variable "asg_deseado" {
  description = "Servidores deseados."
  type        = number
  default     = 1
}

variable "asg_max" {
  description = "Máximo de servidores."
  type        = number
  default     = 2
}

variable "bucket_imagenes" {
  description = "Bucket S3 de las fotos (IMAGENES_BUCKET)."
  type        = string
}
