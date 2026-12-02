import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"

export type Columna<T> = { titulo: string; celda: (fila: T) => React.ReactNode }

export function TablaDatos<T>({ columnas, filas, clave }: { columnas: Columna<T>[]; filas: T[]; clave: (f: T) => string | number }) {
  if (!filas.length) return <p className="text-sm text-muted-foreground">No hay datos.</p>
  return (
    <div className="overflow-x-auto rounded-md border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            {columnas.map((c) => (
              <TableHead key={c.titulo}>{c.titulo}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {filas.map((f) => (
            <TableRow key={clave(f)}>
              {columnas.map((c) => (
                <TableCell key={c.titulo} className="align-top whitespace-normal">
                  {c.celda(f)}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
