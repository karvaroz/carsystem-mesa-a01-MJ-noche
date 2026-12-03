#!/usr/bin/env bash
# Runbook paso 9: crea los roles en RDS y deja la base en v3 con todas las migraciones (db/migraciones), por un túnel de Session Manager.
# Requisitos: plugin de Session Manager, el entorno de Python del proyecto (psycopg), secretos ya cargados
# (cargar-secretos.sh), un servidor encendido con HealthCheck/ReplaceUnhealthy suspendidos.
# Uso (desde la raíz del repositorio):  bash infra/prod/migrar-base.sh [ruta/al/python]
# Todo corre en esta máquina (sin Docker: en Docker Desktop, --network host no ve el túnel).
# Las claves se leen de Secrets Manager / SSM y pasan por variables de entorno: nunca se muestran ni van en argumentos.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"  # la AWS CLI se instaló en ~/.local/bin (setup-instructions de AWS)
REGION=us-east-2
PUERTO=5433
RAIZ=$(git rev-parse --show-toplevel)
PY=${1:-python3}  # o la ruta al Python del entorno del proyecto, p. ej. .venv/bin/python
"$PY" -c "import psycopg" || { echo "El Python $PY no tiene psycopg (pip install -r requirements.txt)."; exit 1; }
command -v session-manager-plugin >/dev/null || { echo "Falta el plugin de Session Manager."; exit 1; }
cd "$RAIZ"

exigir() {  # nombre valor: detiene el script si el valor falta, es "None" o sigue en "pendiente" (sin mostrarlo)
  if [ -z "$2" ] || [ "$2" = "None" ] || [ "$2" = "pendiente" ]; then
    echo "Falta $1 (¿se ejecutó infra/prod/cargar-secretos.sh?)."; exit 1
  fi
}

ENDPOINT=$(aws rds describe-db-instances --region $REGION --db-instance-identifier carsystem --query 'DBInstances[0].Endpoint.Address' --output text)
SECRETO=$(aws rds describe-db-instances --region $REGION --db-instance-identifier carsystem --query 'DBInstances[0].MasterUserSecret.SecretArn' --output text)
ASG=$(aws autoscaling describe-auto-scaling-groups --region $REGION --query "AutoScalingGroups[?contains(AutoScalingGroupName,'carsystem')].AutoScalingGroupName | [0]" --output text)
exigir "el endpoint de RDS" "$ENDPOINT"; exigir "el secreto maestro de RDS" "$SECRETO"; exigir "el Auto Scaling group" "$ASG"
INSTANCIA=$(aws autoscaling describe-auto-scaling-groups --region $REGION --auto-scaling-group-names "$ASG" \
  --query "AutoScalingGroups[0].Instances[?LifecycleState=='InService'] | [0].InstanceId" --output text)
exigir "un servidor InService en $ASG" "$INSTANCIA"
echo "RDS $ENDPOINT · servidor $INSTANCIA"

# Claves: se asignan y luego se exportan, para que un fallo de la CLI detenga el script (set -e).
MASTER_PW=$(aws secretsmanager get-secret-value --region $REGION --secret-id "$SECRETO" --query SecretString --output text \
  | "$PY" -c "import json,sys; print(json.load(sys.stdin)['password'])")
API_PW=$(aws ssm get-parameter --region $REGION --name /carsystem/prod/admin/CARSYSTEM_API_CLAVE --with-decryption --query Parameter.Value --output text)
OWNER_PW=$(aws ssm get-parameter --region $REGION --name /carsystem/prod/admin/CARSYSTEM_OWNER_CLAVE --with-decryption --query Parameter.Value --output text)
exigir "la clave maestra" "$MASTER_PW"; exigir "CARSYSTEM_API_CLAVE" "$API_PW"; exigir "CARSYSTEM_OWNER_CLAVE" "$OWNER_PW"
export ENDPOINT PUERTO RAIZ MASTER_PW API_PW OWNER_PW

LOG=$(mktemp)
# setsid: el túnel y el plugin quedan en su propio grupo de procesos, que se cierra completo al salir.
setsid aws ssm start-session --region $REGION --target "$INSTANCIA" --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters "{\"host\":[\"$ENDPOINT\"],\"portNumber\":[\"5432\"],\"localPortNumber\":[\"$PUERTO\"]}" >"$LOG" 2>&1 &
TUNEL=$!
CONCEDIDO=0

maestro() {  # $1 = "crear" o "revocar"
  "$PY" -I - "$1" <<'PY'
import os, sys, psycopg
from psycopg import sql
conn = psycopg.connect(host=os.environ["ENDPOINT"], hostaddr="127.0.0.1", port=os.environ["PUERTO"], dbname="carsystem",
                       user="carsystem_master", password=os.environ["MASTER_PW"], sslmode="verify-full",
                       sslrootcert=os.path.join(os.environ["RAIZ"], "certs", "rds-global-bundle.pem"), autocommit=True)
if sys.argv[1] == "crear":
    for rol, clave in (("carsystem_owner", os.environ["OWNER_PW"]), ("carsystem_api", os.environ["API_PW"])):
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (rol,)).fetchone():
            conn.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(rol)))
        # Se envía el hash SCRAM, no la clave: no aparece en el texto SQL ni en los registros de la base.
        hash_ = conn.pgconn.encrypt_password(clave.encode(), rol.encode(), b"scram-sha-256").decode()
        conn.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(sql.Identifier(rol), sql.Literal(hash_)))
        print(f"  rol {rol}: listo")
    conn.execute("GRANT CREATE ON DATABASE carsystem TO carsystem_owner")
    conn.execute("GRANT rds_superuser TO carsystem_owner")
    print("  permiso temporal rds_superuser concedido")
else:
    conn.execute("REVOKE rds_superuser FROM carsystem_owner")
    print("  permiso temporal rds_superuser retirado")
conn.close()
PY
}

limpiar() {  # se ejecuta siempre al salir (también con Ctrl+C): retira el permiso temporal y luego cierra el túnel
  local estado=$?
  trap - EXIT INT TERM
  if [ "$CONCEDIDO" = 1 ]; then
    echo "Quitando el permiso temporal…"
    if ! maestro revocar; then
      echo "ATENCIÓN: no se pudo retirar rds_superuser. Como usuario maestro ejecute:"
      echo "  REVOKE rds_superuser FROM carsystem_owner;"
      estado=1
    fi
  fi
  kill -- -"$TUNEL" 2>/dev/null || true
  rm -f "$LOG"
  unset MASTER_PW API_PW OWNER_PW
  exit "$estado"
}
trap limpiar EXIT
trap 'exit 130' INT TERM

for _ in $(seq 30); do (echo >/dev/tcp/127.0.0.1/$PUERTO) 2>/dev/null && break; sleep 1; done
(echo >/dev/tcp/127.0.0.1/$PUERTO) 2>/dev/null || { echo "El túnel no abrió:"; cat "$LOG"; exit 1; }
echo "Túnel abierto en 127.0.0.1:$PUERTO"

echo "Creando roles (idempotente)…"
CONCEDIDO=1  # antes de "crear": si falla a mitad, la limpieza intenta retirar el permiso igual
maestro crear

echo "Aplicando v3 + migraciones (python -m app.db.cargar)…"
CODIF=$("$PY" -c "import os, urllib.parse; print(urllib.parse.quote(os.environ['OWNER_PW'], safe=''))")
URL="postgresql://carsystem_owner:${CODIF}@${ENDPOINT}:${PUERTO}/carsystem?hostaddr=127.0.0.1&sslmode=verify-full&sslrootcert=${RAIZ}/certs/rds-global-bundle.pem"
unset CODIF
ESTADO=0
DATABASE_URL_ADMIN="$URL" DATABASE_URL="$URL" "$PY" -m app.db.cargar || ESTADO=$?
unset URL
[ $ESTADO -eq 0 ] && echo "Base lista: v3 con todas las migraciones." || { echo "cargar terminó con código $ESTADO (revise los conteos arriba). Si la base está en uso y solo sale ERR en clientes, es normal: las migraciones ya se aplicaron. Compruébelo con el SQL de docs/despliegue.md."; exit $ESTADO; }
