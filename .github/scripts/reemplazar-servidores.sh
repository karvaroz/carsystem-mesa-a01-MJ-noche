#!/usr/bin/env bash
# Reemplazo de los servidores de la API (instance refresh) para el flujo Desplegar. Requiere ASG_NOMBRE.
#   comprobar   falla si ya hay un reemplazo en curso. Va antes de publicar nada: ese reemplazo pudo arrancar
#               servidores con la imagen anterior y AWS no admite dos a la vez.
#   reemplazar  inicia uno y espera a que termine. Falla si AWS no lo completa o si se agota la espera.
set -euo pipefail

INTERVALO_S=${INTERVALO_S:-20}
LIMITE_S=${LIMITE_S:-1800} # 30 minutos, por si hay dos servidores; menor que timeout-minutes del flujo

comprobar() {
  local activos
  activos=$(aws autoscaling describe-instance-refreshes --auto-scaling-group-name "$ASG_NOMBRE" \
    --query "length(InstanceRefreshes[?contains(['Pending','InProgress','Cancelling','RollbackInProgress','Baking'], Status)])" \
    --output text)
  if [ "$activos" != "0" ]; then
    echo "::error::Ya hay un reemplazo de servidores en curso. No se publicó nada: espere a que termine y vuelva a desplegar."
    exit 1
  fi
}

reemplazar() {
  local id datos estado avance motivo anterior=""
  # Primero arranca el servidor nuevo y solo después se quita el anterior (igual que en Terraform). Sin esto,
  # AWS usa 90 % y, con un solo servidor, lo termina antes de que el nuevo funcione.
  # InstanceWarmup 420: mayor que el periodo de gracia del grupo (300 s). Hasta que este termina, AWS no actúa sobre la
  # salud que informa el ALB; con esperas iguales podría dar por bueno un servidor que no responde.
  id=$(aws autoscaling start-instance-refresh --auto-scaling-group-name "$ASG_NOMBRE" --preferences '{"MinHealthyPercentage":100,"MaxHealthyPercentage":200,"InstanceWarmup":420}' --query InstanceRefreshId --output text)
  echo "Reemplazo $id iniciado."

  while [ "$SECONDS" -lt "$LIMITE_S" ]; do
    # Un fallo pasajero al consultar no es un fallo del despliegue: se reintenta hasta el límite.
    if datos=$(aws autoscaling describe-instance-refreshes --auto-scaling-group-name "$ASG_NOMBRE" --instance-refresh-ids "$id" \
      --query 'InstanceRefreshes[0].[Status,PercentageComplete,StatusReason]' --output text); then
      IFS=$'\t' read -r estado avance motivo <<<"$datos"
      if [ "$datos" != "$anterior" ]; then
        echo "$estado · $avance % · $motivo"
        anterior=$datos
      fi
      case "$estado" in
        Successful)
          echo "Los servidores ya usan la versión nueva."
          return 0
          ;;
        Failed | Cancelled | RollbackFailed | RollbackSuccessful)
          echo "::error::El reemplazo terminó en $estado: $motivo. La interfaz y la etiqueta de la imagen ya son las nuevas, pero puede haber servidores con la versión anterior. Siga «Si Desplegar falla» en docs/despliegue-operacion.md."
          return 1
          ;;
      esac
    fi
    sleep "$INTERVALO_S"
  done
  echo "::error::El reemplazo $id no terminó en $((LIMITE_S / 60)) minutos (último estado: ${estado:-desconocido}). AWS puede seguir intentándolo. Siga «Si Desplegar falla» en docs/despliegue-operacion.md."
  return 1
}

case "${1:-}" in
  comprobar) comprobar ;;
  reemplazar) reemplazar ;;
  *)
    echo "Uso: $0 comprobar|reemplazar" >&2
    exit 2
    ;;
esac
