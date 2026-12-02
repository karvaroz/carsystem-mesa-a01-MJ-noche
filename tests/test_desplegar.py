"""El despliegue espera el reemplazo de los servidores y falla si no termina bien. `aws` se reemplaza por un doble."""
import os
import re
import subprocess
from pathlib import Path

import jmespath
import pytest
from botocore.session import get_session

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / ".github/scripts/reemplazar-servidores.sh"
# Cada consulta de estado entrega la siguiente línea de "respuestas"; la última se repite. "ERROR" simula un fallo de red.
AWS = """#!/usr/bin/env bash
echo "$*" >> "$DOBLE/llamadas"
case "$2" in
  start-instance-refresh) [ -e "$DOBLE/no-inicia" ] && exit 254; echo id-nuevo ;;
  describe-instance-refreshes)
    if [[ "$*" == *length* ]]; then cat "$DOBLE/activos"; exit; fi
    linea=$(head -n1 "$DOBLE/respuestas")
    [ "$(wc -l < "$DOBLE/respuestas")" -gt 1 ] && sed -i 1d "$DOBLE/respuestas"
    [ "$linea" = ERROR ] && exit 255
    printf '%b\\n' "$linea" ;;
esac
"""


@pytest.fixture
def correr(tmp_path):
    (tmp_path / "aws").write_text(AWS, encoding="utf-8")
    (tmp_path / "aws").chmod(0o755)

    def _correr(orden, respuestas=(), activos="0", limite="30", no_inicia=False):
        (tmp_path / "respuestas").write_text("".join(r + "\n" for r in respuestas), encoding="utf-8")
        (tmp_path / "activos").write_text(activos + "\n", encoding="utf-8")
        if no_inicia:
            (tmp_path / "no-inicia").touch()
        r = subprocess.run(["bash", str(SCRIPT), orden], capture_output=True, text=True, timeout=30, env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}", "DOBLE": str(tmp_path), "ASG_NOMBRE": "carsystem-api",
            "INTERVALO_S": "0", "LIMITE_S": limite})
        llamadas = (tmp_path / "llamadas").read_text(encoding="utf-8")
        return r.returncode, r.stdout + r.stderr, llamadas

    return _correr


def test_termina_bien_solo_cuando_el_reemplazo_termina(correr):
    codigo, salida, llamadas = correr("reemplazar", [r"Pending\tNone\tNone", "ERROR", r"InProgress\t50\tEsperando", r"Successful\t100\tNone"])
    assert codigo == 0, salida
    assert "--instance-refresh-ids id-nuevo" in llamadas  # mira el suyo, no el último
    assert llamadas.count("describe-instance-refreshes") == 4


@pytest.mark.parametrize("estado", ["Failed", "Cancelled", "RollbackFailed", "RollbackSuccessful"])
def test_falla_si_el_reemplazo_no_termina_bien(correr, estado):
    codigo, salida, llamadas = correr("reemplazar", [r"InProgress\t0\tNone", estado + r"\t0\tEl servidor no pasa la comprobación"])
    assert codigo == 1
    assert "::error::" in salida and estado in salida and "El servidor no pasa la comprobación" in salida
    assert llamadas.count("describe-instance-refreshes") == 2  # lo reconoce enseguida, no al agotarse la espera


@pytest.mark.parametrize("respuesta", [r"InProgress\t0\tEsperando", "ERROR"])
def test_falla_si_se_agota_la_espera(correr, respuesta):
    codigo, salida, _ = correr("reemplazar", [respuesta], limite="1")
    assert codigo == 1 and "::error::" in salida


def test_falla_si_aws_no_inicia_el_reemplazo(correr):
    codigo, _, llamadas = correr("reemplazar", [r"Successful\t100\tNone"], no_inicia=True)
    assert codigo != 0 and "describe-instance-refreshes" not in llamadas


def test_comprobar_se_detiene_si_hay_otro_en_curso(correr):
    assert correr("comprobar", activos="0")[0] == 0
    codigo, salida, llamadas = correr("comprobar", activos="1")
    assert codigo == 1 and "::error::" in salida and "start-instance-refresh" not in llamadas


def test_comprobar_cuenta_todo_estado_que_no_sea_final():
    consulta = re.search(r'--query "(length\(.*\))"', SCRIPT.read_text(encoding="utf-8")).group(1)
    estados = get_session().get_service_model("autoscaling").shape_for("InstanceRefreshStatus").enum
    activos = {e for e in estados if jmespath.search(consulta, {"InstanceRefreshes": [{"Status": e}]})}
    assert activos == set(estados) - {"Successful", "Failed", "Cancelled", "RollbackFailed", "RollbackSuccessful"}


def test_la_espera_cabe_en_el_trabajo():
    limite = int(re.search(r"LIMITE_S:-(\d+)", SCRIPT.read_text(encoding="utf-8")).group(1))
    trabajo = int(re.search(r"timeout-minutes: (\d+)", (RAIZ / ".github/workflows/desplegar.yml").read_text(encoding="utf-8")).group(1))
    assert limite / 60 + 15 <= trabajo < 60  # las credenciales de AWS duran una hora


def test_el_flujo_comprueba_antes_de_publicar_y_reemplaza_al_final():
    flujo = (RAIZ / ".github/workflows/desplegar.yml").read_text(encoding="utf-8")
    orden = [flujo.index(x) for x in ("reemplazar-servidores.sh comprobar", "docker push", "ssm put-parameter", "s3 sync",
                                      "reemplazar-servidores.sh reemplazar")]
    assert orden == sorted(orden)
