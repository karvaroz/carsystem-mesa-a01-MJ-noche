// Subida directa a S3 con URL prefirmada (ADR-008): la API firma, el navegador sube y la API comprueba.
import { api } from "@/lib/api"

export type Foto = { id: number; url: string }
export type EntidadFoto = "productos" | "solicitudes"
export const MAX_FOTOS = 5
const LADO_MAXIMO = 1600

/** Error con un mensaje escrito para la persona que sube la foto. */
export class ErrorFoto extends Error {}

/** Reduce la foto y la vuelve a codificar como JPG: las del celular suelen pasar de 5 MB y traen la ubicación (EXIF). */
async function preparar(archivo: File): Promise<Blob> {
  const imagen = await createImageBitmap(archivo).catch(() => {
    throw new ErrorFoto("No se pudo leer la foto. Use un archivo JPG, PNG o WebP.")
  })
  const escala = Math.min(1, LADO_MAXIMO / Math.max(imagen.width, imagen.height))
  const lienzo = document.createElement("canvas")
  lienzo.width = Math.max(1, Math.round(imagen.width * escala))
  lienzo.height = Math.max(1, Math.round(imagen.height * escala))
  const ctx = lienzo.getContext("2d")
  if (!ctx) throw new ErrorFoto("Este navegador no puede preparar la foto.")
  ctx.fillStyle = "#fff" // JPG no tiene transparencia
  ctx.fillRect(0, 0, lienzo.width, lienzo.height)
  ctx.drawImage(imagen, 0, 0, lienzo.width, lienzo.height)
  imagen.close()
  const blob = await new Promise<Blob | null>((listo) => lienzo.toBlob(listo, "image/jpeg", 0.85))
  if (!blob) throw new ErrorFoto("No se pudo preparar la foto.")
  return blob
}

export async function subirFoto(entidad: EntidadFoto, entidadId: string, archivo: File): Promise<void> {
  const foto = await preparar(archivo)
  const { id, url } = await api<{ id: number; url: string }>("POST", "/api/imagenes/subida", {
    entidad, entidad_id: entidadId, tipo_contenido: foto.type, bytes: foto.size,
  })
  const r = await fetch(url, { method: "PUT", headers: { "Content-Type": foto.type }, body: foto })
  if (!r.ok) throw new ErrorFoto("La foto no se pudo subir. Intente de nuevo.")
  await api("POST", `/api/imagenes/${id}/confirmar`)
}
