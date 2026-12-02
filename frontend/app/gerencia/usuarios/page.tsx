"use client"

import { useState } from "react"
import type { DriveStep } from "driver.js"

import { useAvisos } from "@/components/avisos"
import { BotonGuia } from "@/components/boton-guia"
import { useConfirmar } from "@/components/confirmar"
import { CargandoTabla, EstadoError, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, fecha } from "@/lib/api"

type Fila = { id: number; usuario: string; rol: "asesor" | "gerencia"; correo: string | null; activo: number; bloqueado_hasta: string | null; creado_en: string; invitacion_pendiente: number }
const cargar = () => api<Fila[]>("GET", "/api/usuarios")
const SIN_CORREO = "El correo no salió: el envío de correos no está disponible ahora. Desde Acciones puede fijarle una contraseña temporal."
const CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/
const VACIO = { usuario: "", correo: "", rol: "asesor", modo: "invitacion" as "invitacion" | "contrasena", contrasena: "" }
const PASOS: DriveStep[] = [
  { element: "#tabla-usuarios", popover: { title: "Cuentas del equipo", description: "Solo gerencia crea y administra cuentas. No existe registro abierto." } },
  { element: "#acciones-usuario", popover: { title: "Acciones por usuario", description: "Restablecer la contraseña (enlace por correo o temporal), cambiar el correo o el rol, o activar y desactivar la cuenta." } },
  { element: "#form-nuevo-usuario", popover: { title: "Nuevo usuario", description: "Con correo, la persona recibe una invitación para fijar su propia contraseña: usted nunca la conoce." } },
]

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
  const [restablecer, setRestablecer] = useState<{ f: Fila; modo: "enlace" | "temporal"; contrasena: string } | null>(null)
  const [editarCorreo, setEditarCorreo] = useState<{ f: Fila; correo: string } | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Usuarios" }]

  async function crear(e: React.FormEvent) {
    e.preventDefault()
    const err: Record<string, string> = {}
    if (!/^[a-z0-9._-]{3,30}$/.test(nuevo.usuario)) err.usuario = "Use de 3 a 30 letras minúsculas, números, punto, guion o guion bajo."
    if (nuevo.correo && !CORREO.test(nuevo.correo)) err.correo = "Escriba un correo válido."
    if (nuevo.modo === "invitacion" && !nuevo.correo) err.correo = "Para enviar la invitación se necesita el correo."
    if (nuevo.modo === "contrasena" && nuevo.contrasena.length < 10) err.contrasena = "Mínimo 10 caracteres."
    setErrores(err)
    if (Object.keys(err).length) return
    setEnviando(true)
    try {
      const res = await api<{ invitacion_enviada: boolean }>("POST", "/api/usuarios", {
        usuario: nuevo.usuario, rol: nuevo.rol, correo: nuevo.correo || null,
        contrasena: nuevo.modo === "contrasena" ? nuevo.contrasena : null,
      })
      if (nuevo.modo === "invitacion" && !res.invitacion_enviada) avisos.error(`Usuario ${nuevo.usuario} creado. ${SIN_CORREO}`)
      else avisos.exito(nuevo.modo === "invitacion" ? `Invitación enviada a ${nuevo.correo}. El enlace vence en 24 horas.`
        : `Usuario ${nuevo.usuario} creado. Entréguele la contraseña por un canal seguro.`)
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

  function cambiarRol(f: Fila) {
    const rol = f.rol === "gerencia" ? "asesor" : "gerencia"
    confirmar({
      titulo: `¿Cambiar a ${f.usuario} a ${rol === "gerencia" ? "Gerencia" : "Asesor"}?`,
      descripcion: rol === "gerencia" ? "Podrá ver resultados y cartera, cambiar precios y existencias, y administrar usuarios." : "Solo verá la bandeja y las existencias. El cambio aplica de inmediato.",
      accion: "Cambiar rol",
      peligro: rol === "gerencia",
      alConfirmar: async () => {
        try {
          await api("PATCH", `/api/usuarios/${f.id}`, { rol })
          avisos.exito(`${f.usuario} ahora es ${rol === "gerencia" ? "Gerencia" : "Asesor"}.`)
          r.recargar()
        } catch (e) { manejar(e) }
      },
    })
  }

  async function guardarRestablecer() {
    if (!restablecer) return
    setOcupado(true)
    try {
      const res = await api<{ enviado: boolean }>("POST", `/api/usuarios/${restablecer.f.id}/restablecer`,
        restablecer.modo === "enlace" ? { modo: "enlace" } : { modo: "temporal", contrasena: restablecer.contrasena })
      if (restablecer.modo === "enlace" && !res.enviado) avisos.error(SIN_CORREO)
      else avisos.exito(restablecer.modo === "enlace" ? `Enlace enviado a ${restablecer.f.correo}. Vence en 24 horas.` : `Contraseña temporal fijada para ${restablecer.f.usuario}. Sus sesiones abiertas se cerraron.`)
      setRestablecer(null)
      r.recargar()
    } catch (e) { manejar(e) } finally { setOcupado(false) }
  }

  async function guardarCorreo() {
    if (!editarCorreo) return
    if (!CORREO.test(editarCorreo.correo)) { avisos.error("Escriba un correo válido."); return }
    setOcupado(true)
    try {
      await api("PATCH", `/api/usuarios/${editarCorreo.f.id}`, { correo: editarCorreo.correo })
      avisos.exito(`Correo de ${editarCorreo.f.usuario} actualizado.`)
      setEditarCorreo(null)
      r.recargar()
    } catch (e) { manejar(e) } finally { setOcupado(false) }
  }

  if (r.estado === "sin_permiso") return <Pagina titulo="Usuarios" migas={migas}><SinPermiso /></Pagina>
  const filas = ("datos" in r && r.datos) || []

  return (
    <Pagina titulo="Usuarios" migas={migas} descripcion="Cuentas del equipo. Solo gerencia las crea; las contraseñas se guardan cifradas y nunca se muestran."
      acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_usuarios" />}>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section aria-label="Lista de usuarios" id="tabla-usuarios">
          {r.estado === "cargando" && !filas.length && <CargandoTabla filas={3} />}
          {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
          {filas.length > 0 && (
            <TablaDatos titulo="Usuarios del equipo" filas={filas} clave={(f) => f.id} columnas={[
              { titulo: "Usuario", anchoMovil: true, celda: (f) => (
                <span><strong className="block text-navy">{f.usuario}{yo?.usuario === f.usuario && <span className="ml-1 text-[11px] font-normal text-[#6d7d8d]">(usted)</span>}</strong>
                  <span className="text-[11px] text-[#6d7d8d]">{f.correo ?? "Sin correo"}</span></span>
              ) },
              { titulo: "Rol", celda: (f) => (f.rol === "gerencia" ? "Gerencia" : "Asesor") },
              { titulo: "Estado", celda: (f) => f.bloqueado_hasta && new Date(f.bloqueado_hasta) > new Date()
                ? <Insignia tono="alerta">Bloqueado hasta {fecha(f.bloqueado_hasta)}</Insignia>
                : f.activo && f.invitacion_pendiente ? <Insignia tono="alerta">Sin contraseña aún</Insignia>
                : <Insignia tono={f.activo ? "ok" : "neutro"}>{f.activo ? "Activo" : "Inactivo"}</Insignia> },
              { titulo: "Creado", celda: (f) => fecha(f.creado_en) },
              { titulo: "Acciones", sinEtiquetaMovil: true, celda: (f) => (
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button size="sm" variant="outline" id={f.id === filas[0].id ? "acciones-usuario" : undefined} aria-label={`Acciones para ${f.usuario}`}>Acciones ▾</Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem onSelect={() => setRestablecer({ f, modo: f.correo ? "enlace" : "temporal", contrasena: "" })}>{f.invitacion_pendiente ? "Reenviar invitación o fijar contraseña" : "Restablecer contraseña"}</DropdownMenuItem>
                    <DropdownMenuItem onSelect={() => setEditarCorreo({ f, correo: f.correo ?? "" })}>{f.correo ? "Cambiar correo" : "Agregar correo"}</DropdownMenuItem>
                    {yo?.usuario !== f.usuario && <>
                      <DropdownMenuItem onSelect={() => cambiarRol(f)}>Cambiar a {f.rol === "gerencia" ? "Asesor" : "Gerencia"}</DropdownMenuItem>
                      <DropdownMenuSeparator />
                      <DropdownMenuItem onSelect={() => alternar(f)} variant={f.activo ? "destructive" : "default"}>{f.activo ? "Desactivar" : "Activar"}</DropdownMenuItem>
                    </>}
                  </DropdownMenuContent>
                </DropdownMenu>
              ) },
            ]} />
          )}
        </section>

        <form id="form-nuevo-usuario" onSubmit={crear} noValidate className="grid gap-4 rounded-2xl border border-line bg-white p-5" aria-labelledby="t-nuevo">
          <h2 id="t-nuevo" className="text-lg font-bold text-navy">Nuevo usuario</h2>
          <div className="grid gap-1.5"><Label htmlFor="u">Usuario <span className="text-destructive">*</span></Label>
            <Input id="u" autoComplete="off" value={nuevo.usuario} aria-invalid={!!errores.usuario} aria-describedby="u-ayuda"
              onChange={(e) => setNuevo({ ...nuevo, usuario: e.target.value.toLowerCase() })} />
            <span id="u-ayuda" className={errores.usuario ? "text-xs text-destructive" : "text-xs text-[#6d7d8d]"}>{errores.usuario ?? "Letras minúsculas, números, punto o guion (3 a 30)."}</span></div>
          <div className="grid gap-1.5"><Label htmlFor="correo">Correo{nuevo.modo === "invitacion" && <span className="text-destructive"> *</span>}</Label>
            <Input id="correo" type="email" autoComplete="off" value={nuevo.correo} aria-invalid={!!errores.correo} aria-describedby="correo-ayuda"
              onChange={(e) => setNuevo({ ...nuevo, correo: e.target.value })} />
            <span id="correo-ayuda" className={errores.correo ? "text-xs text-destructive" : "text-xs text-[#6d7d8d]"}>{errores.correo ?? "Para invitaciones, recuperar la contraseña y avisos de la bandeja."}</span></div>
          <div className="grid gap-1.5"><Label htmlFor="rol">Rol</Label>
            <NativeSelect id="rol" className="w-full" value={nuevo.rol} onChange={(e) => setNuevo({ ...nuevo, rol: e.target.value })}>
              <NativeSelectOption value="asesor">Asesor: bandeja y existencias</NativeSelectOption>
              <NativeSelectOption value="gerencia">Gerencia: además resultados, precios, existencias, cartera, usuarios y auditoría</NativeSelectOption>
            </NativeSelect></div>
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-medium">¿Cómo entra por primera vez?</legend>
            <label className="flex items-start gap-2 text-sm"><input type="radio" name="modo" className="mt-1 accent-navy" checked={nuevo.modo === "invitacion"} onChange={() => setNuevo({ ...nuevo, modo: "invitacion" })} />
              <span><b>Invitación por correo</b> (recomendado): la persona fija su propia contraseña con un enlace de 24 h.</span></label>
            <label className="flex items-start gap-2 text-sm"><input type="radio" name="modo" className="mt-1 accent-navy" checked={nuevo.modo === "contrasena"} onChange={() => setNuevo({ ...nuevo, modo: "contrasena" })} />
              <span><b>Fijar contraseña</b>: usted la entrega por un canal seguro.</span></label>
          </fieldset>
          {nuevo.modo === "contrasena" && (
            <div className="grid gap-1.5"><Label htmlFor="p">Contraseña <span className="text-destructive">*</span></Label>
              <div className="flex gap-2">
                <Input id="p" type={ver ? "text" : "password"} autoComplete="new-password" value={nuevo.contrasena} aria-invalid={!!errores.contrasena} aria-describedby="p-ayuda"
                  onChange={(e) => setNuevo({ ...nuevo, contrasena: e.target.value })} />
                <Button type="button" variant="outline" onClick={() => setVer(!ver)} aria-pressed={ver}>{ver ? "Ocultar" : "Ver"}</Button>
              </div>
              <span id="p-ayuda" className={errores.contrasena ? "text-xs text-destructive" : "text-xs text-[#6d7d8d]"}>{errores.contrasena ?? "Mínimo 10 caracteres."}</span></div>
          )}
          <Button type="submit" variant="acento" disabled={enviando}>{enviando ? "Creando…" : nuevo.modo === "invitacion" ? "Crear y enviar invitación" : "Crear usuario"}</Button>
        </form>
      </div>

      <Dialog open={restablecer !== null} onOpenChange={(o) => { if (!o && !ocupado) setRestablecer(null) }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Restablecer contraseña de {restablecer?.f.usuario}</DialogTitle>
            <DialogDescription>En ambos casos se cierran sus sesiones abiertas y queda en la auditoría.</DialogDescription>
          </DialogHeader>
          {restablecer && (
            <div className="grid gap-3 text-sm">
              <label className="flex items-start gap-2"><input type="radio" name="modo-r" className="mt-1 accent-navy" disabled={!restablecer.f.correo}
                checked={restablecer.modo === "enlace"} onChange={() => setRestablecer({ ...restablecer, modo: "enlace" })} />
                <span><b>Enviar enlace al correo</b>{restablecer.f.correo ? ` (${restablecer.f.correo})` : ": este usuario no tiene correo"}. Vence en 24 h.</span></label>
              <label className="flex items-start gap-2"><input type="radio" name="modo-r" className="mt-1 accent-navy"
                checked={restablecer.modo === "temporal"} onChange={() => setRestablecer({ ...restablecer, modo: "temporal" })} />
                <span><b>Fijar una contraseña temporal</b> y entregarla por un canal seguro.</span></label>
              {restablecer.modo === "temporal" && (
                <div className="grid gap-1.5"><Label htmlFor="temp">Contraseña temporal</Label>
                  <Input id="temp" type="text" autoComplete="new-password" value={restablecer.contrasena} onChange={(e) => setRestablecer({ ...restablecer, contrasena: e.target.value })} />
                  <span className="text-xs text-[#6d7d8d]">Mínimo 10 caracteres.</span></div>
              )}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setRestablecer(null)} disabled={ocupado}>Cancelar</Button>
            <Button variant="acento" onClick={guardarRestablecer} disabled={ocupado || (restablecer?.modo === "temporal" && (restablecer.contrasena.length < 10))}>
              {ocupado ? "Guardando…" : restablecer?.modo === "enlace" ? "Enviar enlace" : "Fijar contraseña"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={editarCorreo !== null} onOpenChange={(o) => { if (!o && !ocupado) setEditarCorreo(null) }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Correo de {editarCorreo?.f.usuario}</DialogTitle>
            <DialogDescription>Se usa para recuperar la contraseña y para los avisos de nuevas solicitudes.</DialogDescription>
          </DialogHeader>
          {editarCorreo && (
            <div className="grid gap-1.5"><Label htmlFor="nuevo-correo">Correo</Label>
              <Input id="nuevo-correo" type="email" value={editarCorreo.correo} onChange={(e) => setEditarCorreo({ ...editarCorreo, correo: e.target.value })} /></div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditarCorreo(null)} disabled={ocupado}>Cancelar</Button>
            <Button variant="acento" onClick={guardarCorreo} disabled={ocupado}>{ocupado ? "Guardando…" : "Guardar correo"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {dialogo}
    </Pagina>
  )
}
