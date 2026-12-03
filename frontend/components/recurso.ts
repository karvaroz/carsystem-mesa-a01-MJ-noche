"use client"

// Carga de datos con estados explícitos: cargando, listo, error, sin permiso.
// Una sesión vencida (401) lleva a /login/ y vuelve a la página pedida.
import { usePathname, useRouter } from "next/navigation"
import { useCallback, useEffect, useState } from "react"

import { useAvisos } from "@/components/avisos"
import { useSesion } from "@/components/sesion"
import { ApiError } from "@/lib/api"

export type EstadoRecurso<T> =
  | { estado: "cargando"; datos?: T }
  | { estado: "listo"; datos: T }
  | { estado: "error"; mensaje: string; datos?: T }
  | { estado: "sin_permiso" }

export function mensajeDe(e: unknown): string {
  if (e instanceof ApiError) return Object.values(e.campos)[0] ?? e.message
  if (e instanceof TypeError) return "No hay conexión con el servidor. Revise que la aplicación esté encendida."
  return "Ocurrió un error inesperado."
}

/** Para formularios con texto sin guardar: con la sesión vencida no se va a iniciar sesión, se perdería lo escrito. */
export const errorAlGuardar = (ex: unknown) =>
  ex instanceof ApiError && ex.status === 401 ? "Su sesión venció. Inicie sesión en otra pestaña y vuelva a enviar." : mensajeDe(ex)

/** Olvida al usuario antes de ir a /login/: si no, esa página lo cree con sesión y lo devuelve, sin fin. */
function useIrAIngresar() {
  const router = useRouter()
  const ruta = usePathname()
  const { olvidar } = useSesion()
  return useCallback(() => {
    olvidar()
    router.push(`/login/?siguiente=${encodeURIComponent(ruta ?? "/")}`)
  }, [router, ruta, olvidar])
}

/** Para acciones (guardar, cerrar…): 401 → login; resto → aviso de error. Devuelve el mensaje. */
export function useManejarError() {
  const irAIngresar = useIrAIngresar()
  const ruta = usePathname()
  const avisos = useAvisos()
  return useCallback((e: unknown) => {
    if (e instanceof ApiError && e.status === 401 && !ruta?.startsWith("/login")) {
      irAIngresar()
      return ""
    }
    const m = e instanceof ApiError && e.status === 403 ? "No tiene permiso para esta acción." : mensajeDe(e)
    avisos.error(m)
    return m
  }, [irAIngresar, ruta, avisos])
}

export function useRecurso<T>(cargar: () => Promise<T>) {
  const irAIngresar = useIrAIngresar()
  const [version, setVersion] = useState(0)
  const [estado, setEstado] = useState<EstadoRecurso<T>>({ estado: "cargando" })
  const [cargadoEn, setCargadoEn] = useState<Date | null>(null)

  useEffect(() => {
    let vigente = true
    cargar()
      .then((datos) => { if (vigente) { setEstado({ estado: "listo", datos }); setCargadoEn(new Date()) } })
      .catch((e) => {
        if (!vigente) return
        if (e instanceof ApiError && e.status === 401) {
          irAIngresar()
          return
        }
        if (e instanceof ApiError && e.status === 403) setEstado({ estado: "sin_permiso" })
        else setEstado((x) => ({ estado: "error", mensaje: mensajeDe(e), datos: "datos" in x ? x.datos : undefined }))
      })
    return () => { vigente = false }
  }, [cargar, version, irAIngresar])

  const recargar = useCallback(() => {
    setEstado((x) => ({ estado: "cargando", datos: "datos" in x ? x.datos : undefined }))
    setVersion((v) => v + 1)
  }, [])

  /** cargadoEn: cuándo llegaron los datos que se ven (null antes de la primera carga). */
  return { ...estado, recargar, cargadoEn }
}
