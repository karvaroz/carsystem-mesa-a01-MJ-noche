output "topico_alertas" {
  description = "ARN del tópico SNS de alertas."
  value       = aws_sns_topic.alertas.arn
}
