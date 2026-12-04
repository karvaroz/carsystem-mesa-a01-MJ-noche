# Backend de Carsystem 360 (diseño §5.5, 5.8, 5.9): imagen en ECR, servidores
# EC2 en un Auto Scaling group detrás de un ALB interno. Ningún secreto vive
# aquí: los parámetros de SSM se crean con "pendiente" y se llenan fuera de
# Terraform. Se escriben con argumentos de solo escritura (value_wo, Terraform
# >= 1.11): Terraform no lee el valor al refrescar, así que el valor real nunca
# llega al estado ni a un plan guardado.

data "aws_caller_identity" "actual" {}

data "aws_kms_alias" "ssm" {
  name = "alias/aws/ssm"
}

locals {
  prefijo_ssm = "/carsystem/prod/app/"
  nombre_logs = "/carsystem/prod/api"
  cuenta      = data.aws_caller_identity.actual.account_id

  # Parámetros secretos que lee el servidor (SecureString). Los de vendedores
  # son datos personales: tampoco van al repositorio.
  parametros_secretos = toset([
    "DATABASE_URL",
    "SECRET_KEY",
    "GEMINI_API_KEY",
    "MAKE_WEBHOOK_URL",
    "KPI_TOKEN",
    "AGENTE_KEY",
    "WHATSAPP_NUMERO",
    "VENDEDOR_1_NOMBRE",
    "VENDEDOR_1_CORREO",
    "VENDEDOR_2_NOMBRE",
    "VENDEDOR_2_CORREO",
  ])

  # Variables de entorno sin secreto. Las reglas de negocio y GEMINI_MODEL se
  # omiten a propósito: los valores aprobados son los de app/config.py. La excepción
  # es ROAS_UMBRAL: sin él, la alerta de ROAS por Make no se envía.
  entorno = {
    HTTPS           = "1"
    APP_URL         = var.app_url
    REDES_PROXY     = join(",", var.cidr_subredes_app)
    IMAGENES_BUCKET = var.bucket_imagenes
    IMAGENES_REGION = var.region
    # 1 / 0,27 = 3,70. Fijo: si cambia la regla de margen, cámbielo aquí.
    ROAS_UMBRAL = "3.70"
  }

  etiquetas_instancia = {
    Proyecto = "carsystem"
    Entorno  = "prod"
    Gestion  = "terraform"
  }
}

# --- Parámetros de SSM ---

resource "aws_ssm_parameter" "secreto" {
  for_each = local.parametros_secretos

  name = "${local.prefijo_ssm}${each.key}"
  type = "SecureString"
  # Solo escritura: si se sube value_wo_version, Terraform vuelve a escribir
  # "pendiente" y borra el valor cargado a mano. No lo cambie.
  value_wo         = "pendiente"
  value_wo_version = 1
}

# Etiqueta de la imagen a ejecutar; la escribe el CI al desplegar.
resource "aws_ssm_parameter" "imagen" {
  name = "${local.prefijo_ssm}imagen"
  type = "String"
  # Solo escritura: si se sube value_wo_version, Terraform vuelve a escribir
  # "pendiente" y borra el valor cargado a mano. No lo cambie.
  value_wo         = "pendiente"
  value_wo_version = 1
}

# Clave del usuario carsystem_owner (migraciones). El rol de las instancias NO
# puede leerla: está fuera de /carsystem/prod/app/.
resource "aws_ssm_parameter" "clave_owner" {
  name = "/carsystem/prod/admin/CARSYSTEM_OWNER_CLAVE"
  type = "SecureString"
  # Solo escritura: si se sube value_wo_version, Terraform vuelve a escribir
  # "pendiente" y borra el valor cargado a mano. No lo cambie.
  value_wo         = "pendiente"
  value_wo_version = 1
}

# --- ECR y logs ---

resource "aws_ecr_repository" "api" {
  name         = "carsystem-api"
  force_delete = true

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "api" {
  repository = aws_ecr_repository.api.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Conserva las 10 imágenes más recientes"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 10
      }
      action = { type = "expire" }
    }]
  })
}

resource "aws_cloudwatch_log_group" "api" {
  name              = local.nombre_logs
  retention_in_days = 14
}

# --- Rol de las instancias ---

data "aws_iam_policy_document" "confianza_ec2" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "instancia" {
  name               = "carsystem-api-instancia"
  assume_role_policy = data.aws_iam_policy_document.confianza_ec2.json
}

resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.instancia.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

data "aws_iam_policy_document" "instancia" {
  statement {
    sid       = "TokenEcr"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid = "ImagenEcr"
    actions = [
      "ecr:BatchGetImage",
      "ecr:GetDownloadUrlForLayer",
      "ecr:BatchCheckLayerAvailability",
    ]
    resources = [aws_ecr_repository.api.arn]
  }

  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.api.arn}:*"]
  }

  # GetParametersByPath se evalúa contra la ruta pedida (con o sin barra final).
  statement {
    sid     = "ParametrosApp"
    actions = ["ssm:GetParametersByPath"]
    resources = [
      "arn:aws:ssm:${var.region}:${local.cuenta}:parameter/carsystem/prod/app",
      "arn:aws:ssm:${var.region}:${local.cuenta}:parameter/carsystem/prod/app/*",
    ]
  }

  statement {
    sid       = "DescifrarSsm"
    actions   = ["kms:Decrypt"]
    resources = [data.aws_kms_alias.ssm.target_key_arn]
  }

  # Defensa adicional: aunque otra política (por ejemplo la administrada de
  # SSM) permitiera leer parámetros, la clave del dueño queda fuera de alcance.
  statement {
    sid       = "NegarAdmin"
    effect    = "Deny"
    actions   = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath"]
    resources = ["arn:aws:ssm:${var.region}:${local.cuenta}:parameter/carsystem/prod/admin*"]
  }
}

resource "aws_iam_role_policy" "instancia" {
  name   = "carsystem-api"
  role   = aws_iam_role.instancia.id
  policy = data.aws_iam_policy_document.instancia.json
}

resource "aws_iam_instance_profile" "instancia" {
  name = "carsystem-api-instancia"
  role = aws_iam_role.instancia.name
}

# --- Grupos de seguridad ---
# El ALB nace sin reglas de entrada: la tarea 7 agrega la de CloudFront (origen
# VPC). Mientras tanto no recibe tráfico de nadie.

resource "aws_security_group" "alb" {
  name        = "carsystem-alb"
  description = "ALB interno de Carsystem: la entrada la agrega el origen VPC de CloudFront"
  vpc_id      = var.vpc_id

  tags = { Name = "carsystem-alb" }
}

resource "aws_security_group" "app" {
  name        = "carsystem-app"
  description = "Servidores de la API: el puerto 8000 solo desde el ALB"
  vpc_id      = var.vpc_id

  tags = { Name = "carsystem-app" }
}

resource "aws_vpc_security_group_egress_rule" "alb_a_app" {
  security_group_id            = aws_security_group.alb.id
  description                  = "Hacia los servidores de la API"
  referenced_security_group_id = aws_security_group.app.id
  from_port                    = 8000
  to_port                      = 8000
  ip_protocol                  = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "app_desde_alb" {
  security_group_id            = aws_security_group.app.id
  description                  = "API desde el ALB"
  referenced_security_group_id = aws_security_group.alb.id
  from_port                    = 8000
  to_port                      = 8000
  ip_protocol                  = "tcp"
}

# Salida a Internet por el NAT (ECR, SSM, Gemini, Make) y a RDS.
resource "aws_vpc_security_group_egress_rule" "app_salida" {
  security_group_id = aws_security_group.app.id
  description       = "Salida de los servidores (NAT y RDS)"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

# --- ALB interno ---

resource "aws_lb" "this" {
  name               = "carsystem"
  internal           = true
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb.id]
  subnets            = var.subredes_app

  drop_invalid_header_fields = true
  # Mayor que el tiempo de espera de CloudFront hacia el origen (60 s), por las
  # llamadas a Gemini.
  idle_timeout = 75

  tags = { Name = "carsystem" }
}

resource "aws_lb_target_group" "api" {
  name                 = "carsystem-api"
  port                 = 8000
  protocol             = "HTTP"
  vpc_id               = var.vpc_id
  deregistration_delay = 30

  health_check {
    path                = "/api/salud"
    matcher             = "200"
    interval            = 15
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.this.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.api.arn
  }
}

# --- Servidores ---

resource "aws_launch_template" "api" {
  name        = "carsystem-api"
  description = "Servidor de la API de Carsystem (Amazon Linux 2023)"

  # El EC2 resuelve el parámetro público al lanzar: siempre la AMI vigente.
  image_id      = "resolve:ssm:/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
  instance_type = var.tipo_instancia

  update_default_version = true

  iam_instance_profile {
    arn = aws_iam_instance_profile.instancia.arn
  }

  vpc_security_group_ids = [aws_security_group.app.id]

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
    # 2 saltos: el contenedor (red bridge de Docker) necesita las credenciales
    # del rol para firmar las URL de las fotos. Con 1 la respuesta no le llega.
    http_put_response_hop_limit = 2
  }

  block_device_mappings {
    device_name = "/dev/xvda"

    ebs {
      volume_size           = 8
      volume_type           = "gp3"
      encrypted             = true
      delete_on_termination = true
    }
  }

  user_data = base64encode(templatefile("${path.module}/user_data.sh.tftpl", {
    region       = var.region
    prefijo_ssm  = local.prefijo_ssm
    grupo_logs   = local.nombre_logs
    url_ecr      = aws_ecr_repository.api.repository_url
    registro_ecr = split("/", aws_ecr_repository.api.repository_url)[0]
    entorno      = local.entorno
  }))

  tag_specifications {
    resource_type = "instance"
    tags          = merge(local.etiquetas_instancia, { Name = "carsystem-api" })
  }

  tag_specifications {
    resource_type = "volume"
    tags          = merge(local.etiquetas_instancia, { Name = "carsystem-api" })
  }
}

resource "aws_autoscaling_group" "api" {
  name                = "carsystem-api"
  min_size            = var.asg_min
  desired_capacity    = var.asg_deseado
  max_size            = var.asg_max
  vpc_zone_identifier = var.subredes_app
  target_group_arns   = [aws_lb_target_group.api.arn]

  health_check_type         = "ELB"
  health_check_grace_period = 300

  launch_template {
    id      = aws_launch_template.api.id
    version = aws_launch_template.api.latest_version
  }

  instance_refresh {
    strategy = "Rolling"

    preferences {
      min_healthy_percentage = 100
      max_healthy_percentage = 200
      # Mayor que health_check_grace_period: hasta que este termina, AWS no actúa
      # sobre la salud que informa el ALB. Igual que en reemplazar-servidores.sh.
      instance_warmup = 420
    }
  }
}

resource "aws_autoscaling_policy" "cpu" {
  name                   = "carsystem-api-cpu-60"
  autoscaling_group_name = aws_autoscaling_group.api.name
  policy_type            = "TargetTrackingScaling"

  target_tracking_configuration {
    target_value = 60

    predefined_metric_specification {
      predefined_metric_type = "ASGAverageCPUUtilization"
    }
  }
}
