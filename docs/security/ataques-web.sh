#!/usr/bin/env bash
# Batería de ataques al frontend y la API publicados. Ver ataques.md (resultados).
# No inicia sesión ni crea datos válidos: lo que envía es inválido y debe rechazarse.
# Uso: bash ataques-web.sh https://<dominio-del-mvp>   (la URL no va en el repositorio, que es público)
B="${1:?Uso: bash ataques-web.sh https://<dominio-del-mvp>}"; B="${B%/}"
C="curl -sS --retry 4 --retry-all-errors --connect-timeout 30 --max-time 90"
out() { printf '%s | %s | %s\n' "$1" "$2" "$3"; }
code() { $C -o /tmp/body.$$ -D /tmp/head.$$ -w '%{http_code}' "$@"; }
hdr() { grep -i "^$1:" /tmp/head.$$ | head -1 | cut -d' ' -f2- | tr -d '\r'; }
body() { head -c ${1:-200} /tmp/body.$$ | tr '\n' ' '; }

# El bucket de imágenes y un archivo JS se deducen de la propia página
code "$B/" >/dev/null
BUCKET=$(hdr content-security-policy | grep -oE 'https://[a-z0-9.-]+\.s3\.[a-z0-9-]+\.amazonaws\.com' | head -1)/
CHUNK=$(grep -oE '/_next/static/chunks/[^"]+\.js' /tmp/body.$$ | head -1)

# F-01 HTTP sin cifrar
s=$($C -o /dev/null -D /tmp/h1.$$ -w '%{http_code}' "http://${B#https://}/")
out F-01 "HTTP redirige a HTTPS" "$s $(grep -i '^location:' /tmp/h1.$$ | tr -d '\r')"

# F-02 encabezados de la página
code "$B/login/" >/dev/null
out F-02a "CSP script-src" "$(hdr content-security-policy | grep -oE "script-src[^;]*")"
out F-02b "Permissions-Policy" "$(hdr permissions-policy || true)"
out F-02c "HSTS" "$(hdr strict-transport-security)"
out F-02d "Cross-Origin-Opener-Policy" "$(hdr cross-origin-opener-policy || true)"

# F-03 encabezados de la API
s=$(code "$B/api/kpi/publico")
out F-03a "GET /api/kpi/publico" "$s ct=$(hdr content-type) nosniff=$(hdr x-content-type-options) server=$(hdr server) cache=$(hdr cache-control) xcache=$(hdr x-cache)"
grep -qE '@|Taller La 80|Laura G|Restrepo|Hern[aá]n' /tmp/body.$$ && out F-03b "Datos personales en KPI público" "ENCONTRADOS" || out F-03b "Datos personales en KPI público" "no aparecen"
s=$(code "$B/api/auth/yo")
out F-03c "GET /api/auth/yo sin sesión" "$s cache=$(hdr cache-control) xcache=$(hdr x-cache) set-cookie=$(hdr set-cookie) body=$(body 120)"

# F-04 archivos y documentación expuestos
for p in /.env /.git/HEAD /api/docs /api/redoc /api/openapi.json /openapi.json /docs /robots.txt /api/ /api/health /api/salud "$CHUNK.map" /.DS_Store /server.js /terraform.tfstate; do
  s=$(code "$B$p"); out F-04 "GET $p" "$s $(hdr content-type) $(body 90)"
done

# F-05 lectura sin sesión de rutas protegidas
for p in "/api/bandeja?estado=abiertas" /api/usuarios /api/clientes "/api/clientes?q=a" "/api/auditoria?pagina=1" /api/rfm /api/resultados /api/campanas /api/conocimiento /api/reglas-precio /api/productos /api/margen-minimo "/api/imagenes?entidad=solicitud&entidad_id=1"; do
  s=$(code "$B$p"); out F-05 "GET $p sin sesión" "$s $(body 100)"
done

# F-06 escritura sin sesión con cuerpos inválidos (si no hay control de sesión, debe dar 422, nunca cambiar nada)
J='-H Content-Type:application/json'
s=$(code -X PUT $J -d '{"precio_cop":"x"}' "$B/api/productos/FR-101/precio"); out F-06 "PUT precio sin sesión" "$s $(body 100)"
s=$(code -X POST $J -d '{"usuario":1}' "$B/api/usuarios"); out F-06 "POST usuarios sin sesión" "$s $(body 100)"
s=$(code -X POST $J -d '{"resultado":"x"}' "$B/api/solicitudes/1/cierre"); out F-06 "POST cierre sin sesión" "$s $(body 100)"
s=$(code -X POST $J -d '{"porcentaje":"x"}' "$B/api/reglas-precio"); out F-06 "POST reglas sin sesión" "$s $(body 100)"
s=$(code -X POST $J -d '{}' "$B/api/imagenes/subida"); out F-06 "POST imagenes/subida sin sesión" "$s $(body 160)"
s=$(code -X DELETE "$B/api/imagenes/1"); out F-06 "DELETE imagen sin sesión" "$s $(body 100)"

# F-07 CORS desde un sitio ajeno
s=$(code -X OPTIONS -H "Origin: https://atacante.example" -H "Access-Control-Request-Method: POST" "$B/api/solicitudes")
out F-07a "Preflight CORS desde otro origen" "$s ACAO=$(hdr access-control-allow-origin) ACAC=$(hdr access-control-allow-credentials)"
s=$(code -H "Origin: https://atacante.example" "$B/api/catalogo")
out F-07b "GET con Origin ajeno" "$s ACAO=$(hdr access-control-allow-origin)"

# F-08 inyección SQL en el catálogo (solo lectura)
s=$(code "$B/api/catalogo"); n=$(wc -c < /tmp/body.$$); out F-08a "Catálogo normal" "$s ${n} bytes"
for q in "marca=Mazda%27%20OR%20%271%27%3D%271" "marca=%27%3B%20SELECT%20pg_sleep(5)%3B--" "anio=2020%20OR%201%3D1" "linea=%27%29%29%20UNION%20SELECT%20usuario%2Chash_contrasena%20FROM%20usuarios--"; do
  t0=$(date +%s); s=$(code "$B/api/catalogo?$q"); t1=$(date +%s)
  out F-08 "catalogo?$q" "$s $((t1-t0))s $(wc -c < /tmp/body.$$) bytes $(grep -oiE 'syntax|psycopg|sqlstate|traceback|hash_contrasena' /tmp/body.$$ | head -1)"
done

# F-09 XSS reflejado
s=$(code "$B/api/catalogo?marca=%3Cscript%3Ealert(1)%3C%2Fscript%3E"); out F-09a "XSS en API" "$s ct=$(hdr content-type) refleja=$(grep -c '<script>' /tmp/body.$$)"
s=$(code "$B/solicitud/?c=%22%3E%3Cscript%3Ealert(1)%3C/script%3E"); out F-09b "XSS en página con ?c=" "$s refleja=$(grep -c 'alert(1)' /tmp/body.$$)"

# F-10 errores y tamaño
s=$(code -X POST $J -d '{' "$B/api/solicitudes"); out F-10a "JSON roto" "$s $(body 160)"
head -c 3000000 /dev/zero | tr '\0' 'A' > /tmp/big.$$; printf '{"mensaje":"' > /tmp/bigj.$$; cat /tmp/big.$$ >> /tmp/bigj.$$; printf '"}' >> /tmp/bigj.$$
s=$(code -X POST $J --data-binary @/tmp/bigj.$$ "$B/api/solicitudes"); out F-10b "Cuerpo de 3 MB" "$s $(body 120)"

# F-11 Ley 1581: solicitud sin consentimiento (correo .invalid, no entregable)
s=$(code -X POST $J -H "Idempotency-Key: prueba-seguridad-$$" -d '{"nombre":"PRUEBA SEGURIDAD","correo":"prueba@example.invalid","tipo_cliente":"Particular","canal":"Web","items":[{"sku":"FR-101","cantidad":1}],"acepta_ley_1581":false,"autoriza_seguimiento":false}' "$B/api/solicitudes")
out F-11 "Solicitud sin consentimiento" "$s $(body 200)"
s=$(code -X POST $J -H "Idempotency-Key: prueba-seguridad-b-$$" -d '{"nombre":"PRUEBA SEGURIDAD","correo":"prueba@example.invalid","tipo_cliente":"Particular","canal":"Web","items":[{"sku":"FR-101","cantidad":-5}],"acepta_ley_1581":true,"autoriza_seguimiento":false,"precio_unitario":1}' "$B/api/solicitudes")
out F-11b "Cantidad negativa" "$s $(body 200)"

# F-12 límite de peticiones (25 cuerpos vacíos, ninguno válido)
codes=""; for i in $(seq 1 25); do codes="$codes $($C -o /dev/null -w '%{http_code}' -X POST $J -d '{}' "$B/api/solicitudes")"; done
out F-12 "25 POST seguidos a /api/solicitudes" "$(echo $codes | tr ' ' '\n' | sort | uniq -c | tr '\n' ' ')"

# F-13 bucket de imágenes
s=$($C -o /tmp/body.$$ -w '%{http_code}' "$BUCKET"); out F-13 "Listar el bucket de imágenes" "$s $(grep -oE '<Code>[^<]+' /tmp/body.$$)"

# F-14 métodos raros
s=$(code -X TRACE "$B/"); out F-14 "TRACE" "$s"

rm -f /tmp/body.$$ /tmp/head.$$ /tmp/h1.$$ /tmp/big.$$ /tmp/bigj.$$
