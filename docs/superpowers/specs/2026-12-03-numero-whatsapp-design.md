# Pedir el número a quien escribe sin él (agente de WhatsApp)

**Estado:** aprobado, **detenido sin construir** el 3 de diciembre de 2026.

**Limitación conocida:** quien escribe sin número (`from`) no recibe respuesta. El filtro `Solo texto` exige `from`.

**Por qué se detuvo:** la prueba 0 no llegó a enviar nada. El HTTP de Make a Meta respondió `Authentication Error` 190 con las dos clases de llave, también con un token que el depurador de Meta daba por válido. La causa no se conoce. El módulo de WhatsApp de Make no ofrece llamadas libres a la API. El mensaje, la versión `v26.0` y el supuesto de que el número llega después de compartirlo siguen sin probar.

## Problema y objetivo

Meta puede entregar un mensaje con el identificador de usuario (`from_user_id`) y sin número (`from`, `wa_id`) cuando la persona usa nombre de usuario y su número no está disponible para el negocio. El 3 de diciembre uno de esos mensajes desactivó el escenario del agente: la API respondió 422 y el manejador de error también falló. Hoy el filtro `Solo texto` exige `from`, así que esas personas no reciben nada.

**Objetivo:** que reciban una respuesta que les permita compartir su número y seguir con la conversación normal.

**No se busca:** atender por identificador de usuario, cambiar la API o la base, ni escribirles primero.

## Enfoques

| Enfoque | A favor | En contra |
|---|---|---|
| **A. Pedir el número (elegido)** | Conserva el número que usan la vinculación de cotizaciones, el límite diario y el correo al vendedor | Quien no lo comparte no tiene conversación |
| B. Soporte completo del identificador | Sin pasos extra para el cliente | API, migración, Make, correo y despliegue; el vendedor puede quedar sin número |
| C. Dejarlos filtrados | Nada que construir | Siguen sin respuesta |

A se eligió el 3 de diciembre: cabe en el tiempo que queda (los escenarios se apagan después del 12) y no toca el contrato de la API.

## Prueba 0: antes de construir

Todo depende de esto y **no se ha probado**: que, después de compartir el número, Meta lo incluya en los mensajes siguientes. La documentación dice que se incluye si el negocio recibió o envió un mensaje o llamada *de ese número* en los últimos 30 días, o si la persona está en la libreta de contactos del negocio.

1. Con la persona afectada y su permiso, enviar una vez la solicitud de contacto (cuerpo abajo).
2. Ella toca el botón y comparte el número.
3. Escribe «hola». En **History**, el mensaje debe traer `from`.

**Si no trae `from`, este diseño no sirve:** no se construye y se vuelve a decidir entre B y C.

## Cambios en Make

El filtro actual pasa a ser tres rutas de un router puesto justo después de *Watch Events*:

| Ruta | Condición | Acción |
|---|---|---|
| Normal | `type` = `text` y `from` existe | El flujo actual, sin cambios |
| Sin número | `type` = `text`, `from` no existe y `from_user_id` existe | Enviar la solicitud de contacto |
| Número compartido | `type` = `contacts` y `origin` = `contact_request` | Enviar «¡Gracias! Ahora escríbenos de nuevo tu mensaje (si tienes código de cotización, inclúyelo).» |

El módulo de WhatsApp de Make no documenta el envío a un identificador, así que las dos rutas nuevas usan **HTTP** contra Meta: `POST https://graph.facebook.com/<versión>/<Phone number ID>/messages`.

```json
{
  "messaging_product": "whatsapp",
  "recipient_type": "individual",
  "recipient": "<from_user_id>",
  "type": "interactive",
  "interactive": {
    "type": "request_contact_info",
    "body": { "text": "¡Hola! Para atenderte por aquí necesitamos tu número. Toca el botón para compartirlo." },
    "action": { "name": "request_contact_info" }
  }
}
```

La confirmación es un mensaje `text` con el mismo `recipient`. Si en el evento del número compartido `from_user_id` no viene, la prueba 0 debe anotar qué campo identifica a la persona.

- **Manejo de errores:** cada HTTP nuevo lleva *Skip*. Un fallo aquí no puede volver a desactivar el escenario.
- **Qué no se hace con el número compartido:** no se envía a la API ni al agente de IA, ni se copia a otro sitio. Solo sirve para que Meta lo incluya después.
- **Repeticiones:** cada texto sin número vuelve a enviar la solicitud. Se acepta: son pocas personas y no usa el agente de IA.

## Seguridad y datos personales

- **Token de Meta:** el HTTP necesita un token de usuario del sistema con `whatsapp_business_messaging` (paso 6.3 de la guía de Meta, aún no probado). Lo crea y lo pega la dueña en una conexión o llave de Make, nunca en el cuerpo, en el repositorio ni en el chat. Se revoca al retirar el proyecto.
- **Datos:** la persona decide si comparte el número. El historial de Make lo conserva, como hoy con los demás mensajes.
- **Tarjetas de otra persona:** solo se acepta `origin` = `contact_request`; una tarjeta enviada a mano llega con `other` y no recibe respuesta.

## Cómo se comprueba

| Caso | Resultado esperado |
|---|---|
| Texto con número | Igual que hoy |
| Texto sin número | Llega la solicitud de contacto; no se llama a la API |
| Toca el botón | Llega la confirmación |
| Escribe de nuevo | Entra por la ruta normal |
| Token malo en el HTTP nuevo | La ejecución termina y el escenario sigue activo |
| Avisos de entregado o leído | No pasan por ninguna ruta |

## Reversión

Antes de tocar el escenario, exportar su blueprint. Para revertir, importarlo, o quitar las dos rutas nuevas y dejar el filtro `Solo texto` con `from` **Exists**.

## Incluye también

Actualizar `docs/make-paso-a-paso.md` (filtro, router, HTTP y token). Hoy la guía no menciona ni siquiera la condición `from` **Exists** añadida el 3 de diciembre.

## Sin comprobar

- La prueba 0.
- La versión de la API de Meta a usar (la que muestre *API Setup*).
- Que el número de prueba pueda enviar a un identificador, y si exige que la persona esté entre los destinatarios autorizados.
- El costo: la página de módulos de Make advierte que desde el 1 de octubre de 2026 los mensajes de servicio se cobran y no se entregan sin facturación configurada.

Fuentes: [Meta, identificadores de usuario](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids) (leída en parte), [Make, módulos de WhatsApp](https://apps.make.com/whatsapp-business-cloud-modules).
