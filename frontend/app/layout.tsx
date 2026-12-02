import type { Metadata } from "next"
import { Geist, Geist_Mono } from "next/font/google"

import "./globals.css"
import { Encabezado } from "@/components/encabezado"
import { ProveedorSesion } from "@/components/sesion"
import { ThemeProvider } from "@/components/theme-provider"
import { cn } from "@/lib/utils"

const geist = Geist({ subsets: ["latin"], variable: "--font-sans" })
const fontMono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono" })

export const metadata: Metadata = {
  title: "Carsystem 360",
  description: "Catálogo y cotización de repuestos · Carsystem",
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="es" suppressHydrationWarning className={cn("antialiased", fontMono.variable, "font-sans", geist.variable)}>
      <body className="flex min-h-svh flex-col bg-muted/40">
        <ThemeProvider forcedTheme="light">
          <ProveedorSesion>
            <Encabezado />
            {children}
            <footer className="py-6 text-center text-xs text-muted-foreground">
              Carsystem Repuestos · Valle de Aburrá · Lun–vie 7:30–18:00, sáb 7:30–13:00
            </footer>
          </ProveedorSesion>
        </ThemeProvider>
      </body>
    </html>
  )
}
