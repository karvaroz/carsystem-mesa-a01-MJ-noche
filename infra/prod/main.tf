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
  bucket_imagenes   = module.imagenes.bucket
}

module "imagenes" {
  source = "../modules/imagenes"

  app_url = local.app_url
  rol_api = module.backend.rol_api
}

module "datos" {
  source = "../modules/datos"

  vpc_id             = module.red.vpc_id
  subredes_datos     = module.red.subredes_datos
  sg_app_id          = module.backend.sg_app_id
  proteccion_borrado = var.proteccion_borrado
  multi_az           = var.rds_multi_az
  dias_respaldo      = var.rds_dias_respaldo
}

module "frontend" {
  source = "../modules/frontend"

  vpc_id    = module.red.vpc_id
  arn_alb   = module.backend.arn_alb
  dns_alb   = module.backend.dns_alb
  sg_alb_id = module.backend.sg_alb_id

  origen_imagenes = module.imagenes.origen
}

module "observabilidad" {
  source = "../modules/observabilidad"

  correo_alertas           = var.correo_alertas
  sufijo_arn_alb           = module.backend.sufijo_arn_alb
  sufijo_arn_grupo_destino = module.backend.sufijo_arn_grupo_destino
  nombre_asg               = module.backend.nombre_asg
  identificador_rds        = module.datos.identificador_rds
}

module "cicd" {
  source = "../modules/cicd"

  repo_github          = var.repo_github
  arn_ecr              = module.backend.arn_ecr
  arn_parametro_imagen = module.backend.arn_parametro_imagen
  arn_bucket_frontend  = module.frontend.arn_bucket_frontend
  arn_distribucion     = module.frontend.arn_distribucion
  arn_asg              = module.backend.arn_asg
}
