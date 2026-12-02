output "vpc_id" {
  description = "ID de la VPC."
  value       = aws_vpc.this.id
}

output "subredes_publicas" {
  description = "IDs de las subredes públicas."
  value       = aws_subnet.publica[*].id
}

output "subredes_app" {
  description = "IDs de las subredes privadas de aplicación."
  value       = aws_subnet.app[*].id
}

output "subredes_datos" {
  description = "IDs de las subredes privadas de datos."
  value       = aws_subnet.datos[*].id
}

output "cidr_subredes_app" {
  description = "CIDR de las subredes de aplicación (para reglas de grupos de seguridad)."
  value       = aws_subnet.app[*].cidr_block
}

output "id_tabla_rutas_privadas" {
  description = "ID de la tabla de rutas de las subredes de aplicación."
  value       = aws_route_table.privada.id
}
