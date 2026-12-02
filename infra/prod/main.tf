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

# Dominio público de la aplicación. Valor provisional: la tarea 7 lo reemplaza
# por el dominio de CloudFront (https://<id>.cloudfront.net).
locals {
  app_url = "https://pendiente.invalid"
}

module "backend" {
  source = "../modules/backend"

  region            = var.region
  vpc_id            = module.red.vpc_id
  subredes_app      = module.red.subredes_app
  cidr_subredes_app = module.red.cidr_subredes_app
  app_url           = local.app_url
  asg_min           = var.asg_min
  asg_deseado       = var.asg_deseado
  asg_max           = var.asg_max
}

module "datos" {
  source = "../modules/datos"

  vpc_id             = module.red.vpc_id
  subredes_datos     = module.red.subredes_datos
  sg_app_id          = module.backend.sg_app_id
  proteccion_borrado = var.proteccion_borrado
  multi_az           = var.rds_multi_az
}

# Las tareas 7 y 8 agregan aquí los módulos de frontend, observabilidad e iam.
