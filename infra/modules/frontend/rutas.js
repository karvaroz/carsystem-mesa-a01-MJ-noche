// CloudFront Function (runtime cloudfront-js-2.0) del comportamiento por defecto (S3).
// El export estático de Next.js guarda cada página como <ruta>/index.html, y S3 no
// resuelve índices de carpeta: se reescribe la URI antes de buscar el objeto.
// Una página que no existe recibe aquí el 404 del sitio. No se usa custom_error_response
// porque vale para toda la distribución y taparía los errores JSON de /api/*.

// Páginas del export. rutas.test.mjs falla si no coincide con frontend/out.
// Al agregar una página hay que aplicar Terraform ANTES de publicar el frontend.
var PAGINAS = [
  "/", "/baja", "/bandeja", "/cotizar", "/cuenta", "/existencias", "/gerencia", "/gerencia/auditoria",
  "/gerencia/campanas", "/gerencia/clientes", "/gerencia/conocimiento", "/gerencia/diagnostico", "/gerencia/equipo", "/gerencia/listas", "/gerencia/precios",
  "/gerencia/proceso", "/gerencia/productos", "/gerencia/rfm", "/gerencia/usuarios", "/gerencia/vendedores", "/indicadores", "/login", "/marketing",
  "/olvide", "/pedido", "/pqr", "/repuesto", "/restablecer", "/solicitud"
];

var NO_ENCONTRADA = '<!doctype html><html lang="es-CO"><head><meta charset="utf-8">' +
  '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">' +
  '<title>Página no encontrada · Carsystem Repuestos</title><style>' +
  'body{margin:0;background:#f4f6f8;color:#172638;font:16px/1.5 system-ui,sans-serif}' +
  'header{background:#10263d;color:#fff;padding:18px 20px;font-weight:800}' +
  'main{max-width:560px;margin:40px auto;padding:0 20px}h1{color:#10263d;font-size:28px;line-height:1.2}' +
  'a{display:inline-block;margin:8px 16px 0 0;padding:10px 0;color:#10263d;font-weight:700}' +
  '</style></head><body><header>Carsystem Repuestos</header><main><h1>Página no encontrada</h1>' +
  '<p>La dirección no existe o cambió. Puede buscar su repuesto en el catálogo o pedir ayuda a un asesor.</p>' +
  '<a href="/">Ir al catálogo</a><a href="/solicitud/">Solicitar ayuda</a></main></body></html>';

function handler(event) {
  var request = event.request;
  var uri = request.uri;

  // Con extensión es un archivo (JS, imágenes, .txt de navegación de Next): pasa igual.
  if (uri.substring(uri.lastIndexOf("/") + 1).indexOf(".") !== -1) return request;

  var pagina = uri.length > 1 && uri.charAt(uri.length - 1) === "/" ? uri.substring(0, uri.length - 1) : uri;
  if (PAGINAS.indexOf(pagina) === -1) {
    return {
      statusCode: 404,
      statusDescription: "Not Found",
      headers: {
        "content-type": { value: "text/html; charset=utf-8" },
        "cache-control": { value: "no-store" }
      },
      body: { encoding: "text", data: NO_ENCONTRADA }
    };
  }
  request.uri = pagina === "/" ? "/index.html" : pagina + "/index.html";
  return request;
}

// Solo para la prueba con node:test; en CloudFront `module` no existe.
if (typeof module !== "undefined") {
  module.exports = { handler: handler, PAGINAS: PAGINAS };
}
