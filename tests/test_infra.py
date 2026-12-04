"""Pruebas de coherencia de la infraestructura (Terraform) con la aplicación."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _csp_de_cloudfront() -> str:
    texto = (RAIZ / "infra/modules/frontend/main.tf").read_text(encoding="utf-8")
    m = re.search(r'^\s*csp_app\s*=\s*"([^"\n]*)"', texto, re.MULTILINE)
    assert m, "main.tf del frontend debe definir csp_app en un locals"
    return m.group(1)


def test_csp_de_cloudfront_igual_a_la_api(cliente):
    # La API y CloudFront deben enviar la misma política: si una cambia, esta prueba falla.
    respuesta = cliente.get("/api/salud")
    assert respuesta.status_code == 200
    # Sin bucket configurado, la API no agrega el origen de las fotos.
    assert respuesta.headers["content-security-policy"] == _csp_de_cloudfront().replace(" ${var.origen_imagenes}", "")


def test_csp_de_cloudfront_igual_a_la_constante():
    # Sin base de datos: detecta la deriva entre Terraform y app.main.CSP_APP.
    from app.main import CSP_APP
    assert _csp_de_cloudfront() == CSP_APP.format(fotos=" ${var.origen_imagenes}")


def test_permisos_y_aislamiento_de_cloudfront_iguales_a_la_api():
    # Sin base de datos: SR-30 exige los mismos valores en CloudFront (Terraform) y en la API.
    from app.main import COOP, PERMISOS
    texto = (RAIZ / "infra/modules/frontend/main.tf").read_text(encoding="utf-8")
    valores = dict(re.findall(r'^\s*(permisos_app|coop_app)\s*=\s*"([^"\n]*)"', texto, re.MULTILINE))
    assert valores == {"permisos_app": PERMISOS, "coop_app": COOP}


def test_todo_reemplazo_de_servidores_conserva_el_anterior():
    """Sin preferencias, AWS termina el servidor mientras arranca el nuevo: con uno solo, la API queda caída."""
    preferencias = '''--preferences '{"MinHealthyPercentage":100,"MaxHealthyPercentage":200,"InstanceWarmup":420}\''''
    for ruta in (".github/scripts/reemplazar-servidores.sh", "docs/despliegue-operacion.md"):
        lineas = [x for x in (RAIZ / ruta).read_text(encoding="utf-8").splitlines() if "autoscaling start-instance-refresh" in x]
        assert lineas and all(x.count("autoscaling start-instance-refresh") == x.count(preferencias) for x in lineas), ruta
    # La espera tras arrancar debe superar el periodo de gracia: antes de que termine, AWS no mira la salud que informa el ALB.
    terraform = (RAIZ / "infra/modules/backend/main.tf").read_text(encoding="utf-8")
    gracia = re.search(r"health_check_grace_period\s*=\s*(\d+)", terraform)
    assert gracia and int(gracia.group(1)) + 60 <= 420
    # El reemplazo que inicia `terraform apply` usa los mismos valores.
    bloque = re.search(r"instance_refresh \{.*?preferences \{(.*?)\}", terraform, re.DOTALL)
    assert bloque and dict(re.findall(r"(\w+)\s*=\s*(\d+)", bloque.group(1))) == {
        "min_healthy_percentage": "100", "max_healthy_percentage": "200", "instance_warmup": "420"}
