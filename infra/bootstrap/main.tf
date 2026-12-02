# Bucket del estado remoto de Terraform. Se aplica una sola vez, con estado
# local, antes de infra/prod. Lo ejecuta el dueño (diseño §6).
terraform {
  required_version = "~> 1.17"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.74"
    }
  }
}

provider "aws" {
  region = "us-east-2"

  default_tags {
    tags = {
      Proyecto = "carsystem"
      Entorno  = "prod"
      Gestion  = "terraform"
    }
  }
}

data "aws_caller_identity" "actual" {}

resource "aws_s3_bucket" "estado" {
  bucket = "carsystem-tfstate-${data.aws_caller_identity.actual.account_id}"

  # El bucket de estado se conserva: terraform destroy no lo borra.
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "estado" {
  bucket = aws_s3_bucket.estado.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "estado" {
  bucket = aws_s3_bucket.estado.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "estado" {
  bucket = aws_s3_bucket.estado.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

output "bucket_estado" {
  description = "Nombre del bucket para backend.hcl."
  value       = aws_s3_bucket.estado.id
}
