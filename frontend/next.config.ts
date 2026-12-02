import type { NextConfig } from "next"

// Exportación estática: FastAPI (o nginx en Docker) sirve los archivos de out/ en el mismo origen que la API,
// así las cookies de sesión y el token CSRF funcionan sin CORS (ADR-004).
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
}

export default nextConfig
