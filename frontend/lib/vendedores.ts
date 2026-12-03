// Vendedores que reciben por turnos las compras confirmadas por WhatsApp (Gerencia › Vendedores y la bandeja).
export type Vendedor = { id: number; nombre: string; correo: string; activo: number; ultima_asignacion: string | null }

/** Los que se pueden elegir al cambiar el vendedor de una compra: activos y distintos del actual. */
export const paraAsignar = (lista: Vendedor[], actual: number | null): Vendedor[] =>
  lista.filter((v) => v.activo && v.id !== actual)

/** Consecuencia de desactivar a un vendedor, para confirmarla antes. */
export const avisoDesactivar = (lista: Vendedor[], id: number): string =>
  paraAsignar(lista, id).length
    ? "Las compras nuevas por WhatsApp irán a los demás vendedores activos. Las que ya tiene no cambian."
    : "Es el único vendedor activo. El agente no podrá confirmar compras por WhatsApp hasta que active a alguien."
