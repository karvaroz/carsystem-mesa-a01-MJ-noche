import Link from "next/link"

export type Miga = { texto: string; href?: string }

/** Diseño común de página: migas, título, descripción y acciones a la derecha. */
export function Pagina({ titulo, descripcion, migas, acciones, children, ancho = "normal" }: {
  titulo: string
  descripcion?: React.ReactNode
  migas?: Miga[]
  acciones?: React.ReactNode
  children: React.ReactNode
  ancho?: "normal" | "estrecho"
}) {
  return (
    <main id="contenido" className="mx-auto w-full max-w-[1240px] flex-1 px-4 py-5 sm:px-7 sm:py-7">
      <nav aria-label="Ruta" className="mb-4 text-xs text-[#6d7d8d]">
        <ol className="flex flex-wrap items-center gap-2">
          <li><Link href="/" className="hover:text-navy hover:underline">Inicio</Link></li>
          {(migas ?? [{ texto: titulo }]).map((m) => (
            <li key={m.texto} className="flex items-center gap-2">
              <span aria-hidden className="text-[#b2bdc7]">/</span>
              {m.href ? <Link href={m.href} className="hover:text-navy hover:underline">{m.texto}</Link> : <span aria-current="page">{m.texto}</span>}
            </li>
          ))}
        </ol>
      </nav>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-extrabold tracking-tight text-navy sm:text-[28px]">{titulo}</h1>
          {descripcion && <p className="mt-1 text-sm text-muted-foreground">{descripcion}</p>}
        </div>
        {acciones && <div className="flex flex-wrap gap-2.5">{acciones}</div>}
      </div>
      <div className={ancho === "estrecho" ? "max-w-md" : undefined}>{children}</div>
    </main>
  )
}
