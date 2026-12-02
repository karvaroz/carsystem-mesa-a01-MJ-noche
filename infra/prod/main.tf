provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Proyecto = "carsystem"
      Entorno  = "prod"
      Gestion  = "terraform"
    }
  }
}

module "red" {
  source = "../modules/red"

  region = var.region
}

# Las tareas 6 a 8 agregan aquí los módulos de datos, backend, frontend,
# observabilidad e iam.
