// CloudFront Function (runtime cloudfront-js-2.0) del comportamiento por defecto (S3).
// El export estático de Next.js guarda cada página como <ruta>/index.html, y S3 no
// resuelve índices de carpeta: se reescribe la URI antes de buscar el objeto.
function handler(event) {
  var request = event.request;
  var uri = request.uri;

  if (uri.charAt(uri.length - 1) === "/") {
    request.uri = uri + "index.html";
  } else if (uri.substring(uri.lastIndexOf("/") + 1).indexOf(".") === -1) {
    request.uri = uri + "/index.html";
  }
  return request;
}

// Solo para la prueba con node:test; en CloudFront `module` no existe.
if (typeof module !== "undefined") {
  module.exports = { handler: handler };
}
