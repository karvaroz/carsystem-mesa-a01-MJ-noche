import Link from "next/link"

import { Button, buttonVariants } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"

export function CargandoTabla({ filas = 6 }: { filas?: number }) {
  return (
    <div className="grid gap-2 rounded-2xl border border-line bg-white p-4" aria-busy="true" aria-label="Cargando">
      {Array.from({ length: filas }, (_, i) => <Skeleton key={i} className="h-9 w-full" />)}
    </div>
  )
}

export function CargandoTarjetas({ n = 3 }: { n?: number }) {
  return (
    <div className="grid gap-4" aria-busy="true" aria-label="Cargando">
      {Array.from({ length: n }, (_, i) => <Skeleton key={i} className="h-40 w-full rounded-2xl" />)}
    </div>
  )
}

export function EstadoVacio({ titulo, texto, accion }: { titulo: string; texto?: string; accion?: React.ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-line bg-white px-6 py-10 text-center">
      <p className="font-semibold text-ink">{titulo}</p>
      {texto && <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">{texto}</p>}
      {accion && <div className="mt-4">{accion}</div>}
    </div>
  )
}

export function EstadoError({ mensaje, reintentar }: { mensaje: string; reintentar?: () => void }) {
  return (
    <div role="alert" className="rounded-2xl border border-destructive/30 bg-white px-6 py-8 text-center">
      <p className="font-semibold text-destructive">No pudimos cargar esta información</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">{mensaje}</p>
      {reintentar && <Button variant="outline" className="mt-4" onClick={reintentar}>Reintentar</Button>}
    </div>
  )
}

export function SinPermiso() {
  return (
    <div role="alert" className="rounded-2xl border border-line bg-white px-6 py-10 text-center">
      <p className="text-lg font-semibold text-navy">Esta sección no está disponible para su rol</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">Si necesita acceso, pídalo a gerencia.</p>
      <Link href="/bandeja/" className={buttonVariants({ variant: "outline", className: "mt-4" })}>Ir a la bandeja</Link>
    </div>
  )
}
