#!/usr/bin/env bash
# Carga los secretos de producción en SSM (runbook paso 5) sin mostrarlos ni dejarlos en el historial.
# Ejecutar UNA vez, cuando RDS ya exista:  bash infra/prod/cargar-secretos.sh
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
REGION=us-east-2
APP=/carsystem/prod/app
poner() { aws ssm put-parameter --region "$REGION" --name "$1" --type SecureString --overwrite --value "$2" >/dev/null; echo "  ok  $1"; }
aleatorio() { python3 -c "import secrets; print(secrets.token_urlsafe(32))"; }
codificar() { python3 -c "import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=''))" "$1"; }

ENDPOINT=$(aws rds describe-db-instances --region "$REGION" --db-instance-identifier carsystem \
  --query 'DBInstances[0].Endpoint.Address' --output text)
echo "RDS: $ENDPOINT"

echo "Generando SECRET_KEY, KPI_TOKEN y AGENTE_KEY (no se muestran)…"
poner "$APP/SECRET_KEY" "$(aleatorio)"
poner "$APP/KPI_TOKEN" "$(aleatorio)"
poner "$APP/AGENTE_KEY" "$(aleatorio)"

echo "Claves de la base: se generan al azar y se guardan solo en SSM (el paso de la base las lee de ahí)."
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
