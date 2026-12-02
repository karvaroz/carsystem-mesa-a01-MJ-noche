import { cn } from "@/lib/utils"

const TONOS = {
  ok: "bg-ok-bg text-ok",
  alerta: "bg-[#fff5d9] text-[#8a5d00]",
  peligro: "bg-[#fdecec] text-[#b3261e]",
  info: "bg-[#eaf2f9] text-navy-2",
  neutro: "bg-muted text-[#4e6072]",
} as const

/** Estado con punto y texto: nunca depende solo del color. */
export function Insignia({ tono, children, className }: { tono: keyof typeof TONOS; children: React.ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-extrabold whitespace-nowrap before:size-1.5 before:rounded-full before:bg-current", TONOS[tono], className)}>
      {children}
    </span>
  )
}
