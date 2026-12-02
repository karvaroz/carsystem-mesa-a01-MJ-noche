output "bucket" {
  description = "Bucket S3 privado de las fotos (IMAGENES_BUCKET)."
  value       = aws_s3_bucket.imagenes.id
}

output "origen" {
  description = "Origen https del bucket para la CSP; igual a fotos_s3.origen() en la API."
  value       = "https://${aws_s3_bucket.imagenes.bucket_regional_domain_name}"
}
