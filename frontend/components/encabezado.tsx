"use client"

import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"

import { useSesion } from "@/components/sesion"
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { api } from "@/lib/api"
import { useCesta } from "@/lib/cotizacion"
import { cn } from "@/lib/utils"

const CLIENTE = [
  { href: "/", texto: "Catálogo" },
  { href: "/solicitud/", texto: "Solicitar ayuda" },
]
const EQUIPO = [
  { href: "/", texto: "Catálogo" },
  { href: "/bandeja/", texto: "Bandeja" },
  { href: "/cotizar/", texto: "Registrar pedido", ancho: true }, // en el teléfono se abre desde la bandeja
  { href: "/existencias/", texto: "Existencias" },
  { href: "/pqr/", texto: "PQR", ancho: true },
]
const GERENCIA = [
  { grupo: "Resultados", enlaces: [
    { href: "/gerencia/", texto: "Resultados" },
    { href: "/indicadores/", texto: "Indicadores" },
    { href: "/marketing/", texto: "Marketing" },
  ] },
  { grupo: "Ventas", enlaces: [
    { href: "/gerencia/productos/", texto: "Productos" },
    { href: "/gerencia/precios/", texto: "Precios y reglas" },
    { href: "/gerencia/clientes/", texto: "Clientes" },
    { href: "/gerencia/rfm/", texto: "Cartera RFM" },
    { href: "/gerencia/campanas/", texto: "Campañas" },
    { href: "/gerencia/vendedores/", texto: "Vendedores" },
  ] },
  { grupo: "Empresa", enlaces: [
    { href: "/gerencia/equipo/", texto: "Equipo" },
    { href: "/gerencia/proceso/", texto: "Proceso" },
    { href: "/gerencia/listas/", texto: "Proveedores y festivos" },
  ] },
  { grupo: "Sistema", enlaces: [
    { href: "/gerencia/conocimiento/", texto: "Preguntas de la IA" },
    { href: "/gerencia/usuarios/", texto: "Usuarios" },
    { href: "/gerencia/auditoria/", texto: "Auditoría" },
    { href: "/gerencia/diagnostico/", texto: "Diagnóstico" },
  ] },
]
const boton = "flex h-10 items-center gap-2 rounded-xl border border-line bg-white px-3 text-sm font-semibold text-navy hover:border-[#c9d5df]"

export function Encabezado() {
  const { usuario, refrescar } = useSesion()
  const cesta = useCesta()
  const ruta = usePathname() ?? "/"
  const router = useRouter()
  const unidades = cesta.reduce((n, i) => n + i.cantidad, 0)
  const activo = (href: string) => (href === "/" || href === "/gerencia/" ? ruta === href : ruta.startsWith(href))
  // La interfaz solo organiza enlaces; el rol lo verifica la API en cada endpoint (SR-03).
  const enlaces = usuario ? EQUIPO : CLIENTE
  const enGerencia = GERENCIA.some((g) => g.enlaces.some((e) => activo(e.href)))

  async function salir() {
    await api("POST", "/api/auth/logout").catch(() => {})
    refrescar()
    router.push("/")
  }

  return (
    <>
      <a href="#contenido" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[70] focus:rounded-lg focus:bg-white focus:px-3 focus:py-2 focus:text-navy">
        Saltar al contenido
      </a>
      <div className="bg-navy text-xs text-[#c4d1dc]">
        <div className="mx-auto flex max-w-[1240px] flex-wrap justify-between gap-2 px-4 py-2.5 sm:px-7">
          <span><strong className="font-semibold text-white">Carsystem Repuestos</strong> · Valle de Aburrá</span>
          <span className="hidden sm:inline">Asesoría técnica · Lun–vie 7:30–18:00 · Sáb 7:30–13:00</span>
        </div>
      </div>
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2.5 sm:px-7 md:gap-x-8 md:py-3.5">
          <Link href="/" className="flex items-center gap-2.5" aria-label="Carsystem 360, inicio">
            <span aria-hidden className="grid size-9 place-items-center rounded-xl bg-amber text-lg md:size-10 md:text-xl font-black text-navy shadow-[inset_0_-3px_0_rgba(0,0,0,.12)]">C</span>
            <span className="text-lg font-extrabold tracking-tight text-navy md:text-xl">Carsystem <span className="font-semibold text-[#6d7d8d]">360</span></span>
          </Link>
          <nav aria-label="Navegación principal" className="order-3 -mx-2 flex basis-full items-center justify-between text-[13px] sm:text-sm font-semibold text-[#526477] md:order-none md:mx-0 md:flex-1 md:basis-auto md:gap-1">
            {enlaces.map((e) => (
              <Link key={e.href} href={e.href} aria-current={activo(e.href) ? "page" : undefined}
                className={cn("relative rounded-lg px-2 py-2.5 whitespace-nowrap md:px-2.5 md:py-2 hover:bg-muted hover:text-navy",
                  "ancho" in e && "hidden md:block", activo(e.href) && "text-navy after:absolute after:inset-x-2.5 after:-bottom-0.5 after:h-[3px] after:rounded after:bg-amber")}>
                {e.texto}
              </Link>
            ))}
            {usuario?.rol === "gerencia" && (
              <DropdownMenu>
                <DropdownMenuTrigger className={cn("relative rounded-lg px-2 py-2.5 whitespace-nowrap md:px-2.5 md:py-2 hover:bg-muted hover:text-navy",
                  enGerencia && "text-navy after:absolute after:inset-x-2.5 after:-bottom-0.5 after:h-[3px] after:rounded after:bg-amber")}>
                  Gerencia ▾
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start">
                  {GERENCIA.map((g, i) => (
                    <DropdownMenuGroup key={g.grupo} aria-label={g.grupo}>
                      {i > 0 && <DropdownMenuSeparator />}
                      <DropdownMenuLabel>{g.grupo}</DropdownMenuLabel>
                      {g.enlaces.map((e) => (
                        <DropdownMenuItem key={e.href} asChild className={cn("min-h-9", activo(e.href) && "font-semibold text-navy")}>
                          <Link href={e.href} aria-current={activo(e.href) ? "page" : undefined}>{e.texto}</Link>
                        </DropdownMenuItem>
                      ))}
                    </DropdownMenuGroup>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Link id="boton-cotizacion" href="/solicitud/" className={boton} aria-label={`Cotización: ${unidades} ${unidades === 1 ? "repuesto" : "repuestos"}`}>
              <span aria-hidden>▤</span> <span className="hidden sm:inline">Cotización</span>
              <span className="rounded-full bg-amber px-2 text-[11px] font-bold">{unidades}</span>
            </Link>
            {usuario ? (
              <DropdownMenu>
                <DropdownMenuTrigger className={boton} aria-label={`Cuenta de ${usuario.usuario}`}>
                  <span aria-hidden className="grid size-6 place-items-center rounded-full bg-navy text-[11px] text-white uppercase">{usuario.usuario[0]}</span>
                  <span className="hidden sm:inline">{usuario.usuario}</span> ▾
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuLabel>{usuario.usuario} · {usuario.rol === "gerencia" ? "Gerencia" : "Asesor"}</DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem asChild className="min-h-9"><Link href="/cuenta/">Cambiar mi contraseña</Link></DropdownMenuItem>
                  <DropdownMenuItem onSelect={salir} className="min-h-9">Cerrar sesión</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            ) : (
              <Link href="/login/" className={boton}>Equipo <span aria-hidden>↗</span></Link>
            )}
          </div>
        </div>
      </header>
    </>
  )
}
