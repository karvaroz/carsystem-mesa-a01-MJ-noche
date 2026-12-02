"use client"

import { useState } from "react"

import { useAvisos } from "@/components/avisos"
import { useConfirmar } from "@/components/confirmar"
import { CargandoTabla, EstadoError, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, fecha } from "@/lib/api"

type Fila = { id: number; usuario: string; rol: "asesor" | "gerencia"; activo: number; bloqueado_hasta: string | null; creado_en: string }
const cargar = () => api<Fila[]>("GET", "/api/usuarios")
const VACIO = { usuario: "", contrasena: "", rol: "asesor" }

export default function Usuarios() {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { usuario: yo } = useSesion()
  const { confirmar, dialogo } = useConfirmar()
  const r = useRecurso(cargar)
  const [nuevo, setNuevo] = useState(VACIO)
  const [ver, setVer] = useState(false)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [enviando, setEnviando] = useState(false)
  const migas = [{ texto: "Gerencia" }, { texto: "Usuarios" }]

  async function crear(e: React.FormEvent) {
    e.preventDefault()
    const err: Record<string, string> = {}
    if (!/^[a-z0-9._-]{3,30}$/.test(nuevo.usuario)) err.usuario = "Use de 3 a 30 letras minúsculas, números, punto, guion o guion bajo."
    if (nuevo.contrasena.length < 10) err.contrasena = "Mínimo 10 caracteres."
    setErrores(err)
    if (Object.keys(err).length) return
    setEnviando(true)
    try {
      await api("POST", "/api/usuarios", nuevo)
      avisos.exito(`Usuario ${nuevo.usuario} creado. Entregue la contraseña por el formulario docente, nunca en el repositorio.`)
      setNuevo(VACIO)
      r.recargar()
    } catch (ex) { manejar(ex) } finally { setEnviando(false) }
  }

  function alternar(f: Fila) {
    confirmar({
      titulo: f.activo ? `¿Desactivar a ${f.usuario}?` : `¿Activar a ${f.usuario}?`,
      descripcion: f.activo ? "No podrá entrar y su sesión abierta se cerrará de inmediato. Puede reactivarlo después." : "Podrá volver a entrar con su contraseña.",
      accion: f.activo ? "Desactivar" : "Activar",
      peligro: !!f.activo,
      alConfirmar: async () => {
        try {
          await api("PATCH", `/api/usuarios/${f.id}`, { activo: !f.activo })
          avisos.exito(`${f.usuario} ${f.activo ? "desactivado" : "activado"}.`)
          r.recargar()
        } catch (e) { manejar(e) }
      },
    })
  }

  if (r.estado === "sin_permiso") return <Pagina titulo="Usuarios" migas={migas}><SinPermiso /></Pagina>
  const filas = ("datos" in r && r.datos) || []

  return (
    <Pagina titulo="Usuarios" migas={migas} descripcion="Cuentas del equipo. Las contraseñas se guardan cifradas y nunca se muestran.">
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section aria-label="Lista de usuarios">
          {r.estado === "cargando" && !filas.length && <CargandoTabla filas={3} />}
          {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
          {filas.length > 0 && (
            <TablaDatos titulo="Usuarios del equipo" filas={filas} clave={(f) => f.id} columnas={[
              { titulo: "Usuario", celda: (f) => <span className="font-bold text-navy">{f.usuario}{yo?.usuario === f.usuario && <span className="ml-1 text-[11px] font-normal text-[#6d7d8d]">(usted)</span>}</span> },
              { titulo: "Rol", celda: (f) => (f.rol === "gerencia" ? "Gerencia" : "Asesor") },
              { titulo: "Estado", celda: (f) => f.bloqueado_hasta && new Date(f.bloqueado_hasta) > new Date()
                ? <Insignia tono="alerta">Bloqueado hasta {fecha(f.bloqueado_hasta)}</Insignia>
                : <Insignia tono={f.activo ? "ok" : "neutro"}>{f.activo ? "Activo" : "Inactivo"}</Insignia> },
              { titulo: "Creado", celda: (f) => fecha(f.creado_en) },
              { titulo: "Acción", sinEtiquetaMovil: true, celda: (f) => yo?.usuario === f.usuario
                ? <span className="text-[11px] text-[#6d7d8d]">No puede desactivarse a sí mismo</span>
                : <Button size="sm" variant="outline" onClick={() => alternar(f)}>{f.activo ? "Desactivar" : "Activar"}</Button> },
            ]} />
          )}
        </section>
        <form onSubmit={crear} noValidate className="grid gap-4 rounded-2xl border border-line bg-white p-5" aria-labelledby="t-nuevo">
          <h2 id="t-nuevo" className="text-lg font-bold text-navy">Nuevo usuario</h2>
          <div className="grid gap-1.5"><Label htmlFor="u">Usuario <span className="text-destructive">*</span></Label>
            <Input id="u" autoComplete="off" value={nuevo.usuario} aria-invalid={!!errores.usuario} aria-describedby="u-ayuda"
              onChange={(e) => setNuevo({ ...nuevo, usuario: e.target.value.toLowerCase() })} />
            <span id="u-ayuda" className={errores.usuario ? "text-xs text-destructive" : "text-xs text-[#6d7d8d]"}>{errores.usuario ?? "Letras minúsculas, números, punto o guion (3 a 30)."}</span></div>
          <div className="grid gap-1.5"><Label htmlFor="p">Contraseña <span className="text-destructive">*</span></Label>
            <div className="flex gap-2">
              <Input id="p" type={ver ? "text" : "password"} autoComplete="new-password" value={nuevo.contrasena} aria-invalid={!!errores.contrasena} aria-describedby="p-ayuda"
                onChange={(e) => setNuevo({ ...nuevo, contrasena: e.target.value })} />
              <Button type="button" variant="outline" onClick={() => setVer(!ver)} aria-pressed={ver}>{ver ? "Ocultar" : "Ver"}</Button>
            </div>
            <span id="p-ayuda" className={errores.contrasena ? "text-xs text-destructive" : "text-xs text-[#6d7d8d]"}>{errores.contrasena ?? "Mínimo 10 caracteres."}</span></div>
          <div className="grid gap-1.5"><Label htmlFor="rol">Rol</Label>
            <NativeSelect id="rol" className="w-full" value={nuevo.rol} onChange={(e) => setNuevo({ ...nuevo, rol: e.target.value })}>
              <NativeSelectOption value="asesor">Asesor: bandeja y existencias</NativeSelectOption>
              <NativeSelectOption value="gerencia">Gerencia: además precios, RFM, usuarios y auditoría</NativeSelectOption>
            </NativeSelect></div>
          <Button type="submit" variant="acento" disabled={enviando}>{enviando ? "Creando…" : "Crear usuario"}</Button>
        </form>
      </div>
      {dialogo}
    </Pagina>
  )
}
