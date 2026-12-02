// Prueba de la función de CloudFront que reescribe rutas del export estático.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { dirname } from "node:path";
import { handler, PAGINAS } from "./rutas.js";

const reescribe = (uri) => handler({ request: { uri } }).uri;

test("la raíz sirve /index.html", () => assert.equal(reescribe("/"), "/index.html"));
test("una carpeta con barra final sirve su index", () => assert.equal(reescribe("/login/"), "/login/index.html"));
test("una ruta sin extensión sirve su index", () => assert.equal(reescribe("/gerencia/precios"), "/gerencia/precios/index.html"));
test("los archivos estáticos no cambian", () => {
  assert.equal(reescribe("/_next/static/x.js"), "/_next/static/x.js");
  assert.equal(reescribe("/favicon.ico"), "/favicon.ico");
  assert.equal(reescribe("/login/index.txt"), "/login/index.txt");
});
test("devuelve la misma petición, no una respuesta", () => {
  const evento = { request: { uri: "/login/" } };
  assert.equal(handler(evento), evento.request);
});
test("una página que no existe responde el 404 del sitio", () => {
  for (const uri of ["/no-existe", "/no-existe/", "/gerencia/otra/", "/404/", "/constructor"]) {
    const r = handler({ request: { uri } });
    assert.equal(r.statusCode, 404, uri);
    assert.match(r.body.data, /Página no encontrada/);
    assert.doesNotMatch(r.body.data, /no-existe|constructor/); // nunca repite la dirección pedida
  }
});
test("la lista de páginas coincide con el export publicado", () => {
  const out = new URL("../../../frontend/out/", import.meta.url);
  const paginas = readdirSync(out, { recursive: true })
    .map((f) => f.replaceAll("\\", "/"))
    .filter((f) => f.endsWith("index.html"))
    .map((f) => (f === "index.html" ? "/" : `/${dirname(f)}`))
    .filter((p) => p !== "/404" && p !== "/_not-found");
  assert.deepEqual([...PAGINAS].sort(), paginas.sort());
});
test("cabe en el límite de 10 KB de CloudFront Functions", () => {
  assert.ok(readFileSync(new URL("./rutas.js", import.meta.url)).length < 10_000);
});
