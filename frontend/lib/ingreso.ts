import type { Rol } from "@/lib/api"

/** Adónde ir al ingresar. Resuelve la ruta como el navegador (que corrige «/\», tabulaciones y «/.//») y solo acepta páginas de este sitio. */
export function destino(siguiente: string | null, rol: Rol, origen: string): string {
  const inicio = rol === "gerencia" ? "/gerencia/" : "/bandeja/"
  if (!siguiente?.startsWith("/") || !URL.canParse(siguiente, origen)) return inicio
  const u = new URL(siguiente, origen)
  if (u.origin !== origen || u.pathname.startsWith("//") || u.pathname.startsWith("/login")) return inicio
  return u.pathname + u.search + u.hash
}
