# Estado remoto en S3 con bloqueo nativo (sin DynamoDB). El bucket lo crea
# infra/bootstrap una sola vez; su nombre es carsystem-tfstate-<id de la cuenta>.
#
# Configuración parcial: el nombre del bucket no se guarda en el repositorio.
# Después del bootstrap, copia backend.hcl.example a backend.hcl (no versionado),
# pon el nombre real y ejecuta:
#   terraform init -backend-config=backend.hcl
# Para validar sin tocar AWS: terraform init -backend=false
terraform {
  backend "s3" {
    key          = "prod/terraform.tfstate"
    region       = "us-east-2"
    use_lockfile = true
    encrypt      = true
  }
}
