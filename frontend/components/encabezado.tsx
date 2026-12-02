"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"

import { useSesion } from "@/components/sesion"
import { api, type Rol } from "@/lib/api"
import { useCesta } from "@/lib/cotizacion"
import { cn } from "@/lib/utils"

const ENLACES: { href: string; texto: string; roles?: Rol[] }[] = [
  { href: "/", texto: "Catálogo" },
  { href: "/solicitud/", texto: "Solicitar ayuda" },
  { href: "/bandeja/", texto: "Bandeja", roles: ["asesor", "gerencia"] },
  { href: "/existencias/", texto: "Existencias", roles: ["asesor", "gerencia"] },
  { href: "/gerencia/precios/", texto: "Precios", roles: ["gerencia"] },
  { href: "/gerencia/rfm/", texto: "RFM", roles: ["gerencia"] },
  { href: "/gerencia/usuarios/", texto: "Usuarios", roles: ["gerencia"] },
  { href: "/gerencia/auditoria/", texto: "Auditoría", roles: ["gerencia"] },
]

export function Encabezado() {
  const { usuario } = useSesion()
  const cesta = useCesta()
  const ruta = usePathname()
  const unidades = cesta.reduce((n, i) => n + i.cantidad, 0)
  // La interfaz solo oculta enlaces; el rol lo verifica la API (SR-03).
  const visibles = ENLACES.filter((e) => !e.roles || (usuario && e.roles.includes(usuario.rol)))
  return (
    <>
      <div className="bg-navy text-xs text-[#c4d1dc]">
        <div className="mx-auto flex max-w-[1240px] flex-wrap justify-between gap-2 px-4 py-2.5 sm:px-7">
          <span><strong className="font-semibold text-white">Carsystem Repuestos</strong> · Valle de Aburrá</span>
          <span>Asesoría técnica · Lun–vie 7:30–18:00 · Sáb 7:30–13:00</span>
        </div>
      </div>
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-x-10 gap-y-3 px-4 py-4 sm:px-7">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="grid size-[42px] place-items-center rounded-xl bg-amber text-xl font-black text-navy shadow-[inset_0_-3px_0_rgba(0,0,0,.12)]">C</span>
            <span className="text-xl font-extrabold tracking-tight text-navy">Carsystem <span className="font-semibold text-[#8393a3]">360</span></span>
          </Link>
          <nav aria-label="Navegación principal" className="order-3 flex basis-full gap-6 overflow-x-auto pb-1 text-sm md:overflow-visible md:pb-0 font-semibold text-[#526477] md:order-none md:flex-1 md:basis-auto">
            {visibles.map((e) => {
              const activo = e.href === "/" ? ruta === "/" : ruta?.startsWith(e.href)
              return (
                <Link key={e.href} href={e.href} aria-current={activo ? "page" : undefined}
                  className={cn("relative whitespace-nowrap py-1 hover:text-navy", activo && "text-navy after:absolute after:inset-x-0 after:-bottom-1 after:h-[3px] after:rounded after:bg-amber")}>
                  {e.texto}
                </Link>
              )
            })}
          </nav>
          <div className="ml-auto flex items-center gap-2.5">
            <Link id="boton-cotizacion" href="/solicitud/" aria-label={`Ver cotización: ${unidades} repuestos`}
              className="flex items-center gap-2 rounded-xl border border-line bg-white px-3 py-2.5 text-sm font-semibold text-navy hover:border-[#d2dce5]">
              ▤ <span className="hidden sm:inline">Cotización</span>
              <span className="rounded-full bg-amber px-2 text-[11px] font-bold">{unidades}</span>
            </Link>
            {usuario ? (
              <button type="button" onClick={async () => { await api("POST", "/api/auth/logout").catch(() => {}); window.location.href = "/" }}
                className="rounded-xl border border-line bg-white px-3 py-2.5 text-sm font-semibold text-navy hover:border-[#d2dce5]">
                Salir <span className="hidden sm:inline">({usuario.usuario})</span>
              </button>
            ) : (
              <Link href="/login/" className="rounded-xl border border-line bg-white px-3 py-2.5 text-sm font-semibold text-navy hover:border-[#d2dce5]">
                <span className="hidden sm:inline">Equipo</span> ↗
              </Link>
            )}
          </div>
        </div>
      </header>
    </>
  )
}
