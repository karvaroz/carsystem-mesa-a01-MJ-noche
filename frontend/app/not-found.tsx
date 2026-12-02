import Link from "next/link"

import { Pagina } from "@/components/pagina"
import { buttonVariants } from "@/components/ui/button"

export default function NoEncontrada() {
  return (
    <Pagina titulo="Página no encontrada" migas={[{ texto: "Página no encontrada" }]}>
      <div className="rounded-2xl border border-line bg-white p-6">
        <p className="text-muted-foreground">La dirección no existe o cambió. Puede buscar su repuesto en el catálogo o pedir ayuda a un asesor.</p>
        <div className="mt-4 flex flex-wrap gap-2.5">
          <Link href="/" className={buttonVariants({ variant: "acento" })}>Ir al catálogo</Link>
          <Link href="/solicitud/" className={buttonVariants({ variant: "outline" })}>Solicitar ayuda</Link>
        </div>
      </div>
    </Pagina>
  )
}
