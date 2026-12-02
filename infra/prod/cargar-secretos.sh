#!/usr/bin/env bash
# Carga los secretos de producción en SSM (runbook paso 5) sin mostrarlos ni dejarlos en el historial.
# Uso, cuando RDS ya exista:  bash infra/prod/cargar-secretos.sh
# Volver a ejecutarlo ROTA todos los secretos (sesiones, enlaces de baja, Power BI y claves de la base): solo con
# --forzar, y después hay que ejecutar de nuevo infra/prod/migrar-base.sh para que la base use las claves nuevas.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"  # la AWS CLI se instaló en ~/.local/bin (setup-instructions de AWS)
REGION=us-east-2
APP=/carsystem/prod/app
# El valor va por stdin (file:///dev/stdin), no como argumento: no aparece en la lista de procesos.
poner() { printf %s "$2" | aws ssm put-parameter --region "$REGION" --name "$1" --type SecureString --overwrite \
  --value file:///dev/stdin >/dev/null; echo "  ok  $1"; }
aleatorio() { python3 -c "import secrets; print(secrets.token_urlsafe(32))"; }
codificar() { VALOR_CODIF="$1" python3 -c "import os, urllib.parse; print(urllib.parse.quote(os.environ['VALOR_CODIF'], safe=''))"; }

ACTUAL=$(aws ssm get-parameter --region "$REGION" --name "$APP/SECRET_KEY" --with-decryption --query Parameter.Value --output text)
if [ "$ACTUAL" != "pendiente" ] && [ "${1:-}" != "--forzar" ]; then
  echo "Los secretos ya están cargados. Volver a ejecutar este script los rota todos;"
  echo "si es lo que quiere, use --forzar y luego ejecute infra/prod/migrar-base.sh."
  exit 1
fi
unset ACTUAL

ENDPOINT=$(aws rds describe-db-instances --region "$REGION" --db-instance-identifier carsystem \
  --query 'DBInstances[0].Endpoint.Address' --output text)
[ -n "$ENDPOINT" ] && [ "$ENDPOINT" != "None" ] || { echo "No se encontró la instancia RDS carsystem."; exit 1; }
echo "RDS: $ENDPOINT"

echo "Generando SECRET_KEY, KPI_TOKEN y AGENTE_KEY (no se muestran)…"
poner "$APP/SECRET_KEY" "$(aleatorio)"
poner "$APP/KPI_TOKEN" "$(aleatorio)"
poner "$APP/AGENTE_KEY" "$(aleatorio)"

echo "Claves de la base: se generan al azar y se guardan solo en SSM (migrar-base.sh las lee de ahí)."
CLAVE_API=$(aleatorio); CLAVE_OWNER=$(aleatorio)
poner "$APP/DATABASE_URL" "postgresql://carsystem_api:$(codificar "$CLAVE_API")@${ENDPOINT}:5432/carsystem?sslmode=verify-full&sslrootcert=/app/certs/rds-global-bundle.pem"
poner "/carsystem/prod/admin/CARSYSTEM_API_CLAVE" "$CLAVE_API"
poner "/carsystem/prod/admin/CARSYSTEM_OWNER_CLAVE" "$CLAVE_OWNER"
unset CLAVE_API CLAVE_OWNER

echo "Opcionales: escriba el valor y Enter (no se ve en pantalla); Enter vacío lo deja sin configurar."
for NOMBRE in GEMINI_API_KEY MAKE_WEBHOOK_URL WHATSAPP_NUMERO VENDEDOR_1_NOMBRE VENDEDOR_1_CORREO VENDEDOR_2_NOMBRE VENDEDOR_2_CORREO; do
  read -rsp "  $NOMBRE: " VALOR; echo
  if [ -n "$VALOR" ]; then poner "$APP/$NOMBRE" "$VALOR"; else echo "  --  $NOMBRE sin configurar"; fi
  unset VALOR
done
echo "Listo. Para ver el KPI_TOKEN cuando lo necesite Power BI:"
echo "  aws ssm get-parameter --region $REGION --name $APP/KPI_TOKEN --with-decryption --query Parameter.Value --output text"
