variable "app_url" {
  description = "URL pública de la aplicación; único origen que puede subir fotos desde el navegador (CORS)."
  type        = string
}

variable "rol_api" {
  description = "Nombre del rol IAM de los servidores de la API."
  type        = string
}
