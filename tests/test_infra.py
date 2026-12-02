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
