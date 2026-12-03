import { cn } from "@/lib/utils"

export function Kpi({ etiqueta, valor, detalle, tono }: { etiqueta: string; valor: React.ReactNode; detalle?: string; tono?: "alerta" | "peligro" }) {
  return (
    <div className={cn("min-w-0 rounded-2xl border border-line bg-white px-3.5 py-3.5 sm:px-5 sm:py-4",
      tono === "alerta" && "border-[#f3dfb0] bg-[linear-gradient(180deg,#fffdf6,#fff)]",
      tono === "peligro" && "border-[#f3c6c3] bg-[linear-gradient(180deg,#fff8f8,#fff)]")}>
      <p className="mb-2 text-[11px] font-extrabold tracking-[.7px] text-[#6d7d8d] uppercase">{etiqueta}</p>
      <p className={cn("truncate text-lg font-extrabold sm:text-2xl tracking-tight text-navy tabular-nums", tono === "alerta" && "text-[#8a5d00]", tono === "peligro" && "text-[#b3261e]")}>{valor}</p>
      {detalle && <p className="mt-0.5 text-[11px] text-[#6d7d8d]">{detalle}</p>}
    </div>
  )
}

export function Kpis({ children, etiqueta, id }: { children: React.ReactNode; etiqueta: string; id?: string }) {
  return <section id={id} aria-label={etiqueta} className="mb-5 grid grid-cols-2 gap-2.5 sm:gap-3.5 lg:grid-cols-4">{children}</section>
}

export function BarraHerramientas({ children, resultado, id }: { children: React.ReactNode; resultado?: string; id?: string }) {
  return (
    <div id={id} className="mb-3.5 flex flex-wrap items-center gap-2.5 rounded-2xl border border-line bg-white p-3">
      {children}
      {resultado && <span className="w-full text-xs text-muted-foreground md:ml-auto md:w-auto" aria-live="polite">{resultado}</span>}
    </div>
  )
}

export const claseCampo = "h-10 rounded-[10px] border border-line bg-white px-3 text-sm font-semibold text-[#425568] outline-none focus-visible:border-[#c6d3de] focus-visible:ring-3 focus-visible:ring-ring/40"
