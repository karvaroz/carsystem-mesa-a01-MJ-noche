"use client"

// Texto largo en un DialogoFormulario: lo usan Equipo, Proceso y Diagnóstico.
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { ApiError } from "@/lib/api"

/** Para DialogoFormulario: ancho en el escritorio, y si es largo se desplaza por dentro. */
export const ANCHO = "max-h-[90dvh] grid-cols-1 overflow-y-auto sm:max-w-2xl"

/** El navegador cuenta los espacios y la API no: sin esto, un nombre de solo espacios recibiría un error en inglés. */
export function exigirTexto(que: string, texto: string, minimo: number) {
  if (texto.trim().length < minimo) throw new ApiError(`${que}: escriba al menos ${minimo} caracteres.`, 422)
}

/** Texto que ocupa varias líneas en pantalla pero es uno solo: la API no admite saltos de línea. */
export function AreaTexto({ id, etiqueta, valor, cambiar, ...props }: {
  id: string; etiqueta: string; valor: string; cambiar: (v: string) => void
} & Omit<React.ComponentProps<"textarea">, "id" | "value" | "onChange">) {
  return (
    <div className="grid min-w-0 grid-cols-1 gap-1.5">
      <Label htmlFor={id}>{etiqueta}</Label>
      <Textarea id={id} rows={2} className="min-h-9" value={valor} onChange={(e) => cambiar(e.target.value.replace(/\s*[\r\n]+/g, " "))} {...props} />
    </div>
  )
}
