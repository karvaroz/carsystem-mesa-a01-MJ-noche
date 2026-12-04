# Frontend de Carsystem 360 (diseño §5.2-5.4): export estático en S3 privado
# (OAC) y CloudFront con /api/* hacia el ALB interno por origen VPC.

locals {
  # Debe ser idéntica a la que envía la API (app/main.py); tests/test_infra.py lo verifica.
  csp_app = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: ${var.origen_imagenes}; font-src 'self'; connect-src 'self' ${var.origen_imagenes}; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"

  # Iguales a app.main.PERMISOS y al Cross-Origin-Opener-Policy de la API (SR-30); tests/test_infra.py lo verifica.
  permisos_app = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
  coop_app     = "same-origin"

  id_origen_s3  = "s3-frontend"
  id_origen_api = "alb-api"

  # Políticas administradas de CloudFront.
  id_cache_optimizada = "658327ea-f89d-4fab-a63d-7e88639e58f6" # Managed-CachingOptimized
  id_cache_apagada    = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" # Managed-CachingDisabled
}

# --- Bucket privado ---

resource "aws_s3_bucket" "frontend" {
  bucket_prefix = "carsystem-frontend-"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket                  = aws_s3_bucket.frontend.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_cloudfront_origin_access_control" "frontend" {
  name                              = "carsystem-frontend"
  description                       = "Acceso de CloudFront al bucket del frontend"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

data "aws_iam_policy_document" "bucket" {
  statement {
    sid       = "LecturaSoloDesdeCloudFront"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.frontend.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.this.arn]
    }
  }

  # Con ListBucket, S3 responde 404 (y no 403) a las claves inexistentes.
  statement {
    sid       = "ListadoSoloDesdeCloudFront"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.frontend.arn]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.this.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  policy = data.aws_iam_policy_document.bucket.json

  depends_on = [aws_s3_bucket_public_access_block.frontend]
}

# --- Función de reescritura de rutas (solo comportamiento por defecto) ---

resource "aws_cloudfront_function" "rutas" {
  name    = "carsystem-rutas"
  runtime = "cloudfront-js-2.0"
  comment = "Sirve <ruta>/index.html del export estático"
  publish = true
  code    = file("${path.module}/rutas.js")
}

# --- Políticas ---

resource "aws_cloudfront_response_headers_policy" "seguridad" {
  name    = "carsystem-seguridad"
  comment = "Encabezados de seguridad iguales a los de la API"

  security_headers_config {
    content_security_policy {
      content_security_policy = local.csp_app
      override                = true
    }

    strict_transport_security {
      access_control_max_age_sec = 31536000
      override                   = true
    }

    content_type_options {
      override = true
    }

    referrer_policy {
      referrer_policy = "same-origin"
      override        = true
    }

    frame_options {
      frame_option = "DENY"
      override     = true
    }
  }

  # SR-30: los mismos que pone la API; tests/test_infra.py compara permisos_app con app.main.PERMISOS.
  custom_headers_config {
    items {
      header   = "Permissions-Policy"
      value    = local.permisos_app
      override = true
    }
    items {
      header   = "Cross-Origin-Opener-Policy"
      value    = local.coop_app
      override = true
    }
  }
}

# Reenvía todo lo que la API necesita: cookies de sesión, cadena de consulta y la
# IP del visitante (la API la toma de CloudFront-Viewer-Address vía REDES_PROXY).
resource "aws_cloudfront_origin_request_policy" "api" {
  name    = "carsystem-api"
  comment = "Cookies, consulta y dirección del visitante hacia la API"

  cookies_config {
    cookie_behavior = "all"
  }

  query_strings_config {
    query_string_behavior = "all"
  }

  headers_config {
    header_behavior = "allViewerAndWhitelistCloudFront"

    headers {
      items = ["CloudFront-Viewer-Address"]
    }
  }
}

# --- Origen VPC hacia el ALB interno ---

resource "aws_cloudfront_vpc_origin" "alb" {
  vpc_origin_endpoint_config {
    name                   = "carsystem-alb"
    arn                    = var.arn_alb
    http_port              = 80
    https_port             = 443
    origin_protocol_policy = "http-only"

    origin_ssl_protocols {
      items    = ["TLSv1.2"]
      quantity = 1
    }
  }
}

# --- Distribución ---

resource "aws_cloudfront_distribution" "this" {
  enabled             = true
  comment             = "Carsystem 360"
  default_root_object = "index.html"
  price_class         = "PriceClass_100"
  http_version        = "http2and3"

  origin {
    origin_id                = local.id_origen_s3
    domain_name              = aws_s3_bucket.frontend.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend.id
  }

  origin {
    origin_id   = local.id_origen_api
    domain_name = var.dns_alb
    vpc_origin_config {
      vpc_origin_id            = aws_cloudfront_vpc_origin.alb.id
      origin_read_timeout      = 60
      origin_keepalive_timeout = 5
    }
  }

  default_cache_behavior {
    target_origin_id           = local.id_origen_s3
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD", "OPTIONS"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = local.id_cache_optimizada
    response_headers_policy_id = aws_cloudfront_response_headers_policy.seguridad.id

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.rutas.arn
    }
  }

  # La función de rutas NO se asocia aquí: reescribiría las URL de la API.
  ordered_cache_behavior {
    path_pattern               = "/api/*"
    target_origin_id           = local.id_origen_api
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = local.id_cache_apagada
    origin_request_policy_id   = aws_cloudfront_origin_request_policy.api.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.seguridad.id
  }

  # Sin página de error personalizada a propósito: CloudFront la aplica a toda la
  # distribución y reemplazaría los errores JSON de la API (404, 403 SIN_PERMISO).

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
    minimum_protocol_version       = "TLSv1.2_2021"
  }
}

# --- Entrada del ALB desde el origen VPC ---
# Opción 2 de la documentación de AWS: CloudFront crea el grupo de seguridad
# administrado "CloudFront-VPCOrigins-Service-SG" al crear el origen VPC, así que
# solo se puede referenciar después. El data source espera al origen VPC
# (depends_on) y por eso se resuelve durante el apply.
# https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-vpc-origins.html
data "aws_security_group" "origen_vpc" {
  vpc_id = var.vpc_id

  filter {
    name   = "group-name"
    values = ["CloudFront-VPCOrigins-Service-SG"]
  }

  depends_on = [aws_cloudfront_vpc_origin.alb]
}

resource "aws_vpc_security_group_ingress_rule" "alb_desde_cloudfront" {
  security_group_id            = var.sg_alb_id
  description                  = "HTTP 80 desde el origen VPC de CloudFront"
  referenced_security_group_id = data.aws_security_group.origen_vpc.id
  from_port                    = 80
  to_port                      = 80
  ip_protocol                  = "tcp"
}
