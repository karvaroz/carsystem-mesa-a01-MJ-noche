import { cn } from "@/lib/utils"

export type Columna<T> = {
  titulo: string
  celda: (fila: T) => React.ReactNode
  /** Alineación numérica a la derecha en escritorio */
  numerica?: boolean
  /** Oculta la etiqueta en la vista de tarjeta (móvil), p. ej. para botones */
  sinEtiquetaMovil?: boolean
  /** En la tarjeta ocupa todo el ancho (títulos, textos largos, acciones). Por defecto van dos datos por línea. */
  anchoMovil?: boolean
}

/**
 * Tabla accesible que en pantallas angostas (< 768 px) se convierte en tarjetas,
 * dos datos por línea con su etiqueta, sin desplazamiento horizontal.
 */
export function TablaDatos<T>({ columnas, filas, clave, titulo, claseFila }: {
  columnas: Columna<T>[]
  filas: T[]
  clave: (f: T) => string | number
  titulo: string
  claseFila?: (f: T) => string | undefined
}) {
  return (
    <div className="md:overflow-hidden md:rounded-2xl md:border md:border-line md:bg-white md:shadow-[0_4px_16px_rgba(20,40,60,.03)]">
      <table className="w-full border-collapse text-[13px]">
        <caption className="sr-only">{titulo}</caption>
        <thead className="hidden md:table-header-group">
          <tr>
            {columnas.map((c) => (
              <th key={c.titulo} scope="col" className={cn("border-b border-line bg-[#f8fafc] px-3.5 py-3 text-left text-[11px] font-extrabold tracking-[.6px] whitespace-nowrap text-[#6d7d8d] uppercase", c.numerica && "text-right")}>
                {c.titulo}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="grid gap-3 md:table-row-group">
          {filas.map((f) => (
            <tr key={clave(f)} className={cn("grid grid-cols-2 gap-x-3 overflow-hidden rounded-2xl border border-line bg-white px-3.5 py-2 md:table-row md:rounded-none md:border-0 md:border-b md:border-[#eef2f6] md:last:border-b-0 md:hover:bg-[#fbfcfe]", claseFila?.(f))}>
              {columnas.map((c) => (
                <td key={c.titulo} className={cn("grid min-w-0 content-start gap-0.5 py-1.5 md:table-cell md:px-3.5 md:py-3 md:align-middle", c.anchoMovil && "col-span-2", c.numerica && "md:text-right md:tabular-nums")}>
                  {!c.sinEtiquetaMovil && (
                    <span className="flex-none text-left text-[10px] font-extrabold tracking-[.6px] text-[#6d7d8d] uppercase md:hidden">{c.titulo}</span>
                  )}
                  <span className="min-w-0 md:block">{c.celda(f)}</span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
