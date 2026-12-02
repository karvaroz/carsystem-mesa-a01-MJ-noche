// Exportación a CSV en el navegador. Las celdas que empiezan por = + - @ se anteponen con '
// para que Excel no las ejecute como fórmula (inyección de CSV).
export function descargarCsv(nombre: string, encabezados: string[], filas: (string | number)[][]) {
  const celda = (v: string | number) => {
    let s = String(v ?? "")
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s
    return /[",;\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  const texto = "﻿" + [encabezados, ...filas].map((f) => f.map(celda).join(";")).join("\r\n")
  const url = URL.createObjectURL(new Blob([texto], { type: "text/csv;charset=utf-8" }))
  const a = document.createElement("a")
  a.href = url
  a.download = nombre
  a.click()
  URL.revokeObjectURL(url)
}
