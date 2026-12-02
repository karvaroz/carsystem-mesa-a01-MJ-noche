# Red de Carsystem 360 (diseño §5.1): VPC nueva con subredes públicas,
# de aplicación y de datos en dos zonas.

resource "aws_vpc" "this" {
  cidr_block           = var.cidr_vpc
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "carsystem" }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id

  tags = { Name = "carsystem" }
}

# --- Subredes ---

resource "aws_subnet" "publica" {
  count = length(var.zonas)

  vpc_id            = aws_vpc.this.id
  cidr_block        = var.cidr_subredes_publicas[count.index]
  availability_zone = var.zonas[count.index]

  tags = { Name = "carsystem-publica-${substr(var.zonas[count.index], -1, 1)}" }
}

resource "aws_subnet" "app" {
  count = length(var.zonas)

  vpc_id            = aws_vpc.this.id
  cidr_block        = var.cidr_subredes_app[count.index]
  availability_zone = var.zonas[count.index]

  tags = { Name = "carsystem-app-${substr(var.zonas[count.index], -1, 1)}" }
}

resource "aws_subnet" "datos" {
  count = length(var.zonas)

  vpc_id            = aws_vpc.this.id
  cidr_block        = var.cidr_subredes_datos[count.index]
  availability_zone = var.zonas[count.index]

  tags = { Name = "carsystem-datos-${substr(var.zonas[count.index], -1, 1)}" }
}

# --- NAT Gateway regional (uno solo para la VPC, modo automático) ---
# Verificado en hashicorp/aws 6.74.0: availability_mode = "regional" se crea con
# vpc_id y sin subnet_id. Necesita el Internet Gateway ya creado.

resource "aws_nat_gateway" "this" {
  vpc_id            = aws_vpc.this.id
  availability_mode = "regional"

  tags = { Name = "carsystem" }

  depends_on = [aws_internet_gateway.this]
}

# --- Tablas de rutas ---

resource "aws_route_table" "publica" {
  vpc_id = aws_vpc.this.id

  tags = { Name = "carsystem-publica" }
}

resource "aws_route" "publica_internet" {
  route_table_id         = aws_route_table.publica.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.this.id
}

resource "aws_route_table_association" "publica" {
  count = length(var.zonas)

  subnet_id      = aws_subnet.publica[count.index].id
  route_table_id = aws_route_table.publica.id
}

# Subredes de aplicación: salida a Internet por el NAT.
resource "aws_route_table" "privada" {
  vpc_id = aws_vpc.this.id

  tags = { Name = "carsystem-privada" }
}

resource "aws_route" "privada_nat" {
  route_table_id         = aws_route_table.privada.id
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = aws_nat_gateway.this.id
}

resource "aws_route_table_association" "app" {
  count = length(var.zonas)

  subnet_id      = aws_subnet.app[count.index].id
  route_table_id = aws_route_table.privada.id
}

# Subredes de datos: sin ruta a Internet (solo la ruta local de la VPC).
resource "aws_route_table" "datos" {
  vpc_id = aws_vpc.this.id

  tags = { Name = "carsystem-datos" }
}

resource "aws_route_table_association" "datos" {
  count = length(var.zonas)

  subnet_id      = aws_subnet.datos[count.index].id
  route_table_id = aws_route_table.datos.id
}

# --- Endpoint de gateway para S3 (gratuito) ---
# El tráfico de la API hacia S3 no pasa por el NAT.

resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.this.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.privada.id, aws_route_table.datos.id]

  tags = { Name = "carsystem-s3" }
}
