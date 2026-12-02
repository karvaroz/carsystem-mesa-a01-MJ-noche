# Base de datos de Carsystem 360 (diseño §5.6): RDS PostgreSQL 17 en las
# subredes de datos, sin ruta a Internet.
#
# Roles dentro de la base (ADR-007): el usuario maestro de RDS se usa una sola
# vez; carsystem_owner (dueño del esquema, migraciones) y carsystem_api (login
# de la API, sin DDL) se crean con SQL fuera de Terraform. Ninguna contraseña
# pasa por Terraform: la del maestro la guarda RDS en Secrets Manager.

resource "aws_db_subnet_group" "this" {
  name       = "carsystem"
  subnet_ids = var.subredes_datos

  tags = { Name = "carsystem" }
}

resource "aws_security_group" "rds" {
  name        = "carsystem-rds"
  description = "RDS de Carsystem: solo el puerto 5432 desde los servidores de la API"
  vpc_id      = var.vpc_id

  tags = { Name = "carsystem-rds" }
}

resource "aws_vpc_security_group_ingress_rule" "rds_desde_app" {
  security_group_id            = aws_security_group.rds.id
  description                  = "PostgreSQL desde los servidores de la API"
  referenced_security_group_id = var.sg_app_id
  from_port                    = 5432
  to_port                      = 5432
  ip_protocol                  = "tcp"
}

resource "aws_db_instance" "this" {
  identifier = "carsystem"

  engine         = "postgres"
  engine_version = "17"
  instance_class = "db.t4g.micro"

  db_name  = "carsystem"
  username = "carsystem_master"
  # La contraseña del maestro la genera y rota RDS en Secrets Manager
  # (≈ USD 0,40 al mes, diseño §10). Nunca aparece en Terraform.
  manage_master_user_password = true

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false
  multi_az               = var.multi_az
  availability_zone      = var.multi_az ? null : var.zona

  backup_retention_period    = var.dias_respaldo
  copy_tags_to_snapshot      = true
  auto_minor_version_upgrade = true

  deletion_protection = var.proteccion_borrado
  skip_final_snapshot = true

  tags = { Name = "carsystem" }
}
