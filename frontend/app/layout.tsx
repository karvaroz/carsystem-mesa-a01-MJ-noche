import type { Metadata } from "next"
import { Geist, Geist_Mono } from "next/font/google"

import "./globals.css"
import { ProveedorAvisos } from "@/components/avisos"
import { BotonWhatsapp } from "@/components/boton-whatsapp"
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
            <ProveedorAvisos>
            <Encabezado />
            {children}
            <footer className="mx-auto flex w-full max-w-[1240px] flex-col justify-between gap-2 px-4 py-6 text-[11px] text-[#6d7d8d] sm:flex-row sm:px-7">
              <span>© Carsystem Repuestos · Valle de Aburrá</span>
              <span>Atención: Lun–vie 7:30–18:00 · Sáb 7:30–13:00</span>
            </footer>
            <BotonWhatsapp />
            </ProveedorAvisos>
          </ProveedorSesion>
        </ThemeProvider>
      </body>
    </html>
  )
}
