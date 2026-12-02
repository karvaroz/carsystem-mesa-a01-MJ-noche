# Fotos de productos y solicitudes (diseño §5.7, ADR-008): bucket privado. El
# navegador sube y lee con URL prefirmadas que firma la API con su rol.

resource "aws_s3_bucket" "imagenes" {
  bucket_prefix = "carsystem-imagenes-"
  # El entorno se destruye después de la evaluación (P-6).
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "imagenes" {
  bucket                  = aws_s3_bucket.imagenes.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "imagenes" {
  bucket = aws_s3_bucket.imagenes.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

data "aws_iam_policy_document" "bucket" {
  statement {
    sid       = "SoloTls"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.imagenes.arn, "${aws_s3_bucket.imagenes.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "imagenes" {
  bucket = aws_s3_bucket.imagenes.id
  policy = data.aws_iam_policy_document.bucket.json

  depends_on = [aws_s3_bucket_public_access_block.imagenes]
}

# El navegador solo puede subir desde el dominio de la aplicación.
resource "aws_s3_bucket_cors_configuration" "imagenes" {
  bucket = aws_s3_bucket.imagenes.id

  cors_rule {
    allowed_methods = ["PUT", "GET"]
    allowed_origins = [var.app_url]
    allowed_headers = ["content-type"]
    max_age_seconds = 3600
  }
}

# Subidas que nadie confirmó.
resource "aws_s3_bucket_lifecycle_configuration" "imagenes" {
  bucket = aws_s3_bucket.imagenes.id

  rule {
    id     = "borrar-pendientes"
    status = "Enabled"

    filter {
      prefix = "pendientes/"
    }

    expiration {
      days = 1
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# --- Permiso del rol de los servidores ---

data "aws_iam_policy_document" "api" {
  # Copiar un objeto usa GetObject y PutObject.
  statement {
    sid     = "Fotos"
    actions = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [
      "${aws_s3_bucket.imagenes.arn}/pendientes/*",
      "${aws_s3_bucket.imagenes.arn}/imagenes/*",
    ]
  }

  # Con ListBucket, S3 responde 404 (y no 403) si el archivo aún no se subió.
  statement {
    sid       = "DistinguirNoSubida"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.imagenes.arn]
  }
}

resource "aws_iam_role_policy" "api" {
  name   = "carsystem-fotos"
  role   = var.rol_api
  policy = data.aws_iam_policy_document.api.json
}
