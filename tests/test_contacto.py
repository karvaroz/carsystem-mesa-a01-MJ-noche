"""Contacto público para el botón flotante de WhatsApp (aprobado por el dueño, 2026-12-02)."""
import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.main import crear_app


@pytest.mark.parametrize("numero, esperado", [("15550001111", "15550001111"), ("", None)])
def test_contacto_es_publico_y_solo_trae_el_numero(cfg, numero, esperado):
    app = crear_app(dataclasses.replace(cfg, whatsapp_numero=numero, agente_key="clave-secreta",
                                        vendedores=(("Ana Vendedora", "ana.v@example.com"),)), seguimiento_activo=False)
    with TestClient(app) as c:
        r = c.get("/api/contacto")
    assert r.status_code == 200
    assert r.json() == {"whatsapp_numero": esperado}


def test_contacto_es_de_solo_lectura(cliente):
    assert cliente.post("/api/contacto", json={"whatsapp_numero": "1"}).status_code == 405
