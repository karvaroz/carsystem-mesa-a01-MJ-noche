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

# Dominio público de la aplicación (https://<id>.cloudfront.net).
locals {
  app_url = "https://${module.frontend.dominio_cloudfront}"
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

module "frontend" {
  source = "../modules/frontend"

  vpc_id    = module.red.vpc_id
  arn_alb   = module.backend.arn_alb
  dns_alb   = module.backend.dns_alb
  sg_alb_id = module.backend.sg_alb_id
}

# La tarea 8 agrega aquí los módulos de observabilidad e iam.
