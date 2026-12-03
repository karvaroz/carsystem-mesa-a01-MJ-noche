"""Cliente de Gemini solo del lado del servidor (SEC-08, SR-05, SR-08).

Envía el mínimo: mensaje, vehículo y referencias; nunca nombre, correo ni teléfono.
La salida se valida; un borrador con cifras de dinero se descarta. Si falla, la bandeja sigue sin IA.
"""
import json
import logging
import re
from pathlib import Path

import httpx

from app.agente import montos

log = logging.getLogger("carsystem.gemini")
PROMPT = Path(__file__).with_name("prompts") / "borrador_v1.md"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
ESQUEMA = {
    "type": "OBJECT",
    "properties": {
        "urgencia": {"type": "STRING", "enum": ["alta", "media", "baja"]},
        "borrador": {"type": "STRING"},
        "datos_faltantes": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["urgencia", "borrador", "datos_faltantes"],
}
# Además de los montos que reconoce app/agente/montos.py: cantidades en palabras, miles con separador y enteros de 4+
# dígitos. Un año de vehículo (1950–2039) no es un precio, salvo que siga una moneda, unidad o decimal ("2000 c/u").
_PARECE_PRECIO = re.compile(
    r"\$|€|usd|\bcop(?![a-záéíóúñ])|cop\b|pesos|d[oó]lares|\beuros?\b|\blucas\b|\d\s*%|por\s*ciento|\bmil\b(?!\s+(?:gracias|disculpas))|\d\s*mil\b|mill[oó]n"
    r"|\b(?:cuestan?|valen?)\s+\d+(?!\d|\s*(?:d[ií]as|mes|años))|\wcientos\b|\d['’]\d{3}"
    r"|\d{1,3}(?:\.\d{3})+|\d{1,3}(?:[,\s]\d{3})+(?!\d)"
    r"|(?<!\d)(?!(?:19[5-9]|20[0-3])\d(?!\d|[.,]\d|\s*(?:c/u|/\s*u|cada|(?:la|por)\s+unidad|k\b)))\d{4,}", re.IGNORECASE)


def menciona_precio(texto: str) -> bool:
    return bool(_PARECE_PRECIO.search(texto) or montos.extraer(texto))


def _correo_o_telefono(texto: str) -> str:
    texto = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[correo]", texto)
    return re.sub(r"\+?\d[\d\s-]{6,}\d", "[número]", texto)


def construir_entrada(mensaje: str, vehiculo: dict, items: list[dict], conocimiento: list[dict]) -> str:
    kb = "\n".join(f"- {k['pregunta']} {k['respuesta']}" for k in conocimiento)
    refs = "\n".join(f"- {i['sku']} · {i['producto']} · cantidad {i['cantidad']} · {i['motivo']}" for i in items)
    veh = " ".join(str(v) for v in (vehiculo.get("marca"), vehiculo.get("linea"), vehiculo.get("anio")) if v) or "no indicado"
    return (
        f"{PROMPT.read_text(encoding='utf-8')}\n\nConocimiento de la empresa:\n{kb}\n\n"
        f"Vehículo: {veh}\nReferencias pedidas:\n{refs}\n\n"
        f"<solicitud>\n{_correo_o_telefono(mensaje or '(sin mensaje)')[:2000]}\n</solicitud>"
    )


def validar_salida(datos: dict) -> dict | None:
    if not isinstance(datos, dict) or datos.get("urgencia") not in ("alta", "media", "baja"):
        return None
    borrador = datos.get("borrador")
    if not isinstance(borrador, str) or not borrador.strip() or menciona_precio(borrador):
        return None
    faltantes = [str(x)[:120] for x in datos.get("datos_faltantes") or [] if isinstance(x, str)][:10]
    return {"urgencia": datos["urgencia"], "borrador": borrador.strip()[:2000], "datos_faltantes": faltantes}


def sugerir(cfg, texto_entrada: str) -> dict | None:
    if not cfg.gemini_api_key:
        return None
    try:
        r = httpx.post(
            URL.format(modelo=cfg.gemini_model),
            headers={"x-goog-api-key": cfg.gemini_api_key, "Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": texto_entrada}]}],
                "generationConfig": {"responseMimeType": "application/json", "responseSchema": ESQUEMA, "temperature": 0.2},
            },
            timeout=10.0,
        )
        r.raise_for_status()
        texto = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        resultado = validar_salida(json.loads(texto))
        if resultado is None:
            log.warning("Salida de Gemini descartada por no cumplir el esquema o contener cifras")
        else:
            log.info("Gemini respondió %s con un borrador válido", r.status_code)
        return resultado
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        log.warning("Gemini no disponible: %s", type(e).__name__)
        return None
