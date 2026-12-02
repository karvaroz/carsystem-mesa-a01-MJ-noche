// Huella del código de la interfaz: CI verifica que frontend/out se recompiló tras cada cambio.
//   node scripts/huella.mjs            escribe out/.huella (se ejecuta solo después de "npm run build")
//   node scripts/huella.mjs --verificar falla si out/.huella no coincide con el código actual
import { createHash } from "node:crypto"
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs"
import { join } from "node:path"

const ENTRADAS = ["app", "components", "lib", "hooks", "public", "package-lock.json", "next.config.ts", "postcss.config.mjs", "components.json", "tsconfig.json"]
const SALIDA = "out/.huella"

function archivos(ruta) {
  if (!existsSync(ruta)) return []
  if (statSync(ruta).isFile()) return [ruta]
  return readdirSync(ruta).sort().flatMap((n) => archivos(join(ruta, n)))
}

const h = createHash("sha256")
for (const f of ENTRADAS.flatMap(archivos)) {
  h.update(f.replaceAll("\\", "/") + "\0")
  h.update(readFileSync(f, "utf8").replaceAll("\r\n", "\n"))
}
const huella = h.digest("hex")

if (process.argv.includes("--verificar")) {
  const guardada = existsSync(SALIDA) ? readFileSync(SALIDA, "utf8").trim() : "(no existe)"
  if (guardada !== huella) {
    console.error(`frontend/out está desactualizado: ejecute "npm run build" en frontend/ y suba out/.\n  esperada ${huella}\n  guardada ${guardada}`)
    process.exit(1)
  }
  console.log("frontend/out coincide con el código de la interfaz.")
} else {
  writeFileSync(SALIDA, huella + "\n")
  console.log(`Huella escrita en ${SALIDA}`)
}
