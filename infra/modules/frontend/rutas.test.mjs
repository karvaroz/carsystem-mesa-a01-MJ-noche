// Prueba de la función de CloudFront que reescribe rutas del export estático.
import test from "node:test";
import assert from "node:assert/strict";
import { handler } from "./rutas.js";

const reescribe = (uri) => handler({ request: { uri } }).uri;

test("la raíz sirve /index.html", () => assert.equal(reescribe("/"), "/index.html"));
test("una carpeta con barra final sirve su index", () => assert.equal(reescribe("/login/"), "/login/index.html"));
test("una ruta sin extensión sirve su index", () => assert.equal(reescribe("/catalogo"), "/catalogo/index.html"));
test("los archivos estáticos no cambian", () => {
  assert.equal(reescribe("/_next/static/x.js"), "/_next/static/x.js");
  assert.equal(reescribe("/favicon.ico"), "/favicon.ico");
});
test("devuelve la misma petición, no una respuesta", () => {
  const evento = { request: { uri: "/login/" } };
  assert.equal(handler(evento), evento.request);
});
