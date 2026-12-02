output "dominio_cloudfront" {
  description = "Dominio público de la aplicación (<id>.cloudfront.net)."
  value       = aws_cloudfront_distribution.this.domain_name
}

output "id_distribucion" {
  description = "ID de la distribución de CloudFront (para invalidar la caché)."
  value       = aws_cloudfront_distribution.this.id
}

output "bucket_frontend" {
  description = "Bucket S3 privado con el export estático."
  value       = aws_s3_bucket.frontend.id
}

output "arn_bucket_frontend" {
  description = "ARN del bucket S3 del frontend."
  value       = aws_s3_bucket.frontend.arn
}

output "arn_distribucion" {
  description = "ARN de la distribución de CloudFront."
  value       = aws_cloudfront_distribution.this.arn
}
