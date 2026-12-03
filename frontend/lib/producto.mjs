/** Patrón estricto de SKU: dos letras mayúsculas, guion y tres dígitos. Los SKU que no lo cumplen se ignoran. */
const SKU_RE = /^([A-Z]{2})-([0-9]{3})$/

/**
 * Sugiere el siguiente SKU libre de una categoría: el prefijo (dos letras) más usado en la categoría,
 * en orden alfabético si hay empate, y el número más alto con ese prefijo en TODOS los productos, más uno.
 * Devuelve "" si la categoría no tiene productos o si el número supera 999.
 * @param {{ sku: string, categoria: string }[]} productos
 * @param {string} categoria
 * @returns {string}
 */
export function sugerirSku(productos, categoria) {
  const delCategoria = productos.filter((p) => p.categoria === categoria)
  if (!delCategoria.length) return ""
  const cuenta = new Map()
  for (const p of delCategoria) {
    const m = SKU_RE.exec(p.sku)
    if (m) cuenta.set(m[1], (cuenta.get(m[1]) ?? 0) + 1)
  }
  if (!cuenta.size) return ""
  const prefijo = [...cuenta.entries()].sort(([a, na], [b, nb]) => nb - na || (a < b ? -1 : a > b ? 1 : 0))[0][0]
  let maximo = 0
  for (const p of productos) {
    const m = SKU_RE.exec(p.sku)
    if (m && m[1] === prefijo) maximo = Math.max(maximo, Number(m[2]))
  }
  const siguiente = maximo + 1
  if (siguiente > 999) return ""
  return `${prefijo}-${String(siguiente).padStart(3, "0")}`
}

/**
 * Indica si el precio se puede calcular automáticamente: marca, línea y los dos años deben estar llenos (sin contar espacios).
 * @param {{ marca: string, linea: string, anio_desde: string, anio_hasta: string }} v
 * @returns {boolean}
 */
export function precioAutomatico(v) {
  return [v.marca, v.linea, v.anio_desde, v.anio_hasta].every((x) => x.trim() !== "")
}
