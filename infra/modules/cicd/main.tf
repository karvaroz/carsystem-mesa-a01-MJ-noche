# Despliegue desde GitHub Actions sin claves de larga vida (diseño §5.10):
# OIDC de GitHub + un rol ligado al entorno de GitHub `produccion` del repositorio
# (un job con `environment:` recibe sub = repo:<repo>:environment:produccion; con sujetos inmutables,
# <repo> = owner@id/repo@id).
# El dueño restringe las ramas de despliegue de ese entorno a main.

# thumbprint_list es opcional desde el proveedor AWS 5.81: AWS valida el
# certificado de token.actions.githubusercontent.com con sus CA raíz de
# confianza, por lo que no se fija ninguna huella.
# Si la cuenta ya tiene este proveedor OIDC (solo puede haber uno por URL),
# hay que importarlo en vez de crearlo.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "confianza" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.repo_github}:environment:produccion"]
    }
  }
}

resource "aws_iam_role" "despliegue" {
  name                 = "carsystem-despliegue-github"
  assume_role_policy   = data.aws_iam_policy_document.confianza.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "despliegue" {
  # El token de ECR no admite restringir el recurso.
  statement {
    sid       = "EcrToken"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid = "EcrSubirImagen"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:InitiateLayerUpload",
      "ecr:UploadLayerPart",
      "ecr:CompleteLayerUpload",
      "ecr:PutImage",
      # docker push comprueba el manifiesto recién subido (HEAD); sin esto ECR responde 403 al final del push.
      "ecr:BatchGetImage",
    ]
    resources = [var.arn_ecr]
  }

  statement {
    sid       = "SsmEtiquetaImagen"
    actions   = ["ssm:PutParameter"]
    resources = [var.arn_parametro_imagen]
  }

  # aws s3 sync --delete necesita listar, subir y borrar objetos.
  statement {
    sid       = "S3ListarBucket"
    actions   = ["s3:ListBucket"]
    resources = [var.arn_bucket_frontend]
  }

  statement {
    sid       = "S3ObjetosFrontend"
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${var.arn_bucket_frontend}/*"]
  }

  statement {
    sid       = "CloudFrontInvalidar"
    actions   = ["cloudfront:CreateInvalidation"]
    resources = [var.arn_distribucion]
  }

  statement {
    sid       = "AsgIniciarRefresco"
    actions   = ["autoscaling:StartInstanceRefresh"]
    resources = [var.arn_asg]
  }

  # DescribeInstanceRefreshes no admite permisos a nivel de recurso.
  statement {
    sid       = "AsgConsultarRefresco"
    actions   = ["autoscaling:DescribeInstanceRefreshes"]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "despliegue" {
  name   = "despliegue"
  role   = aws_iam_role.despliegue.id
  policy = data.aws_iam_policy_document.despliegue.json
}
