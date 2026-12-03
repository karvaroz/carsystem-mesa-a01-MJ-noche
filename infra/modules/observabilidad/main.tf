# Observabilidad y presupuesto (diseño §5.9, §7): tópico SNS con correo,
# alarmas de ALB, EC2 y RDS, y presupuesto mensual con avisos al mismo correo.

resource "aws_sns_topic" "alertas" {
  name = "carsystem-alertas"
}

# El dueño debe confirmar la suscripción desde el correo que envía AWS.
resource "aws_sns_topic_subscription" "correo" {
  topic_arn = aws_sns_topic.alertas.arn
  protocol  = "email"
  endpoint  = var.correo_alertas
}

# CloudWatch debe poder publicar en el tópico.
data "aws_iam_policy_document" "publicar_alarmas" {
  statement {
    sid       = "PublicarDesdeCloudWatch"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alertas.arn]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.actual.account_id]
    }
  }
}

data "aws_caller_identity" "actual" {}

resource "aws_sns_topic_policy" "alertas" {
  arn    = aws_sns_topic.alertas.arn
  policy = data.aws_iam_policy_document.publicar_alarmas.json
}

# --- ALB ---

resource "aws_cloudwatch_metric_alarm" "alb_5xx" {
  alarm_name          = "carsystem-alb-5xx"
  alarm_description   = "La API devolvió 5 o más errores 5xx en 5 minutos."
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HTTPCode_Target_5XX_Count"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 5
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alertas.arn]

  dimensions = {
    LoadBalancer = var.sufijo_arn_alb
  }
}

resource "aws_cloudwatch_metric_alarm" "alb_sin_salud" {
  alarm_name          = "carsystem-alb-servidores-no-sanos"
  alarm_description   = "Hay al menos un servidor no sano durante 5 minutos."
  namespace           = "AWS/ApplicationELB"
  metric_name         = "UnHealthyHostCount"
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 5
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alertas.arn]

  dimensions = {
    LoadBalancer = var.sufijo_arn_alb
    TargetGroup  = var.sufijo_arn_grupo_destino
  }
}

# --- EC2 (dimensión del Auto Scaling group) ---

resource "aws_cloudwatch_metric_alarm" "ec2_cpu" {
  alarm_name          = "carsystem-ec2-cpu-alta"
  alarm_description   = "CPU de los servidores por encima de 80 % durante 10 minutos."
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alertas.arn]

  dimensions = {
    AutoScalingGroupName = var.nombre_asg
  }
}

# Vigila los créditos excedentes y no el saldo: un t3 nuevo arranca casi en 0, así que
# el saldo bajaba del umbral en cada despliegue. En modo unlimited el excedente sostenido
# es lo que puede generar cobro.
resource "aws_cloudwatch_metric_alarm" "ec2_creditos" {
  alarm_name          = "carsystem-ec2-creditos-cpu-bajos"
  alarm_description   = "Los servidores (t3) gastaron más de 20 créditos de CPU excedentes."
  namespace           = "AWS/EC2"
  metric_name         = "CPUSurplusCreditBalance"
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 20
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alertas.arn]

  dimensions = {
    AutoScalingGroupName = var.nombre_asg
  }
}

# --- RDS ---

resource "aws_cloudwatch_metric_alarm" "rds_cpu" {
  alarm_name          = "carsystem-rds-cpu-alta"
  alarm_description   = "CPU de la base de datos por encima de 80 % durante 10 minutos."
  namespace           = "AWS/RDS"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alertas.arn]

  dimensions = {
    DBInstanceIdentifier = var.identificador_rds
  }
}

resource "aws_cloudwatch_metric_alarm" "rds_espacio" {
  alarm_name          = "carsystem-rds-poco-espacio"
  alarm_description   = "Menos de 2 GiB libres en el disco de la base de datos."
  namespace           = "AWS/RDS"
  metric_name         = "FreeStorageSpace"
  statistic           = "Minimum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 2147483648 # 2 GiB en bytes
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alertas.arn]

  dimensions = {
    DBInstanceIdentifier = var.identificador_rds
  }
}

# --- Presupuesto ---

resource "aws_budgets_budget" "mensual" {
  name         = "carsystem-mensual"
  budget_type  = "COST"
  limit_amount = tostring(var.limite_presupuesto_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # La cuenta se paga con créditos: si se restan, el gasto queda en 0 y los avisos no llegan.
  cost_types {
    include_credit = false
  }

  dynamic "notification" {
    for_each = [50, 80, 100]

    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.correo_alertas]
    }
  }
}
