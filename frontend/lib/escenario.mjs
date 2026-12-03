/**
 * ¿Qué pasa si se invierte menos? Reduce la inversión y mantiene el ROAS combinado, sin redondearlo.
 * Las campañas sin inversión no cuentan: sus ventas no dependen de la pauta.
 * @param {{ inversion_cop: number, valor_ventas_cop: number }[]} campanas
 * @param {number} reduccionPct de 0 a 100
 * @returns {{ inversion: number, nueva: number, ahorro: number, ventas: number, roas: number | null }}
 */
export function escenario(campanas, reduccionPct) {
  const pauta = campanas.filter((c) => c.inversion_cop > 0)
  const inversion = pauta.reduce((s, c) => s + c.inversion_cop, 0)
  if (!inversion) return { inversion: 0, nueva: 0, ahorro: 0, ventas: 0, roas: null }
  const vendido = pauta.reduce((s, c) => s + c.valor_ventas_cop, 0)
  const nueva = Math.round((inversion * (100 - reduccionPct)) / 100)
  return { inversion, nueva, ahorro: inversion - nueva, ventas: Math.round((nueva * vendido) / inversion), roas: vendido / inversion }
}
