# Pedir el número a quien escribe sin él: plan de implementación

> **Detenido el 3 de diciembre de 2026 en la tarea 1, paso 2** (`Authentication Error` 190). Ninguna tarea se completó. Ver el estado en la spec.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** que quien escribe sin número reciba un botón para compartirlo y pueda seguir la conversación normal.

**Architecture:** solo Make. Un router después de *Watch Events* separa tres casos; las dos rutas nuevas llaman a Meta por HTTP. La API y la base no cambian.

**Tech Stack:** Make (escenario «Carsystem · agente WhatsApp», ID 8948940), WhatsApp Cloud API.

**Spec:** [2026-12-03-numero-whatsapp-design.md](../specs/2026-12-03-numero-whatsapp-design.md)

## Global Constraints

- **La tarea 1 decide si se sigue.** Si después de compartir el número el mensaje no trae `from`, se detiene todo y se vuelve a la spec.
- El token de Meta lo crea y lo pega la dueña en una llave o conexión de Make. Nunca en un cuerpo, en el repositorio, en capturas ni en el chat.
- Cada envío de un mensaje a una persona y cada cambio del escenario activo necesita el sí de la dueña en ese momento.
- No anotar en el repositorio números, nombres ni identificadores de personas.
- Cada módulo HTTP nuevo lleva *Skip* como manejador de error y «Errores HTTP» activado.
- El número compartido no se envía a la API ni al agente de IA.

## Review Focus

1. Avisos de entregado o leído (sin `messages`): no pasan por ninguna ruta.
2. Tarjeta de contacto enviada a mano (`origin` = `other`): sin respuesta y sin error.
3. Imagen o audio sin número: sin respuesta y sin error.
4. La persona ignora el botón y vuelve a escribir: recibe el botón otra vez; el escenario sigue activo.
5. Meta rechaza el envío (token vencido, destinatario no autorizado): la ejecución termina y el escenario sigue activo.

---

### Task 1: Prueba 0 (compuerta)

**Quién:** la dueña crea el token y envía; el agente lee el historial.

**Produces:** la versión de la API, el *Phone number ID*, la llave de Make `carsystem-meta-token` y los nombres reales de los campos del evento de contacto.

- [ ] **Step 1: Token.** Crear el token permanente con `whatsapp_business_messaging` ([guía de Meta](../../meta-whatsapp-paso-a-paso.md), paso 6.3) y guardarlo en Make → **Credentials → Keys** → API key `carsystem-meta-token`, encabezado `Authorization`, valor `Bearer <token>`.
- [ ] **Step 2: Envío único.** En un escenario nuevo **sin activar**, un módulo *HTTP → Make a request* con esa llave: `POST https://graph.facebook.com/<versión de API Setup>/<Phone number ID>/messages`, JSON de la spec, `recipient` = el `from_user_id` de la ejecución del 4 dic 00:44 (hora de Make). Avisar antes a la persona. *Run once*.
  Esperado: HTTP 200 con `messages[0].id`. Con error: anotar el código y detenerse.
- [ ] **Step 3: Compartir.** La persona toca el botón. En **History** del agente aparece un evento `type` = `contacts`.
  Anotar: si `origin` = `contact_request`, y si vienen `from`, `from_user_id` o ambos.
- [ ] **Step 4: Compuerta.** La persona escribe «hola».
  Esperado: el evento trae `messages[].from` y la ejecución llega al envío de WhatsApp. **Si no trae `from`, detenerse.**
- [ ] **Step 5: Anotar el resultado** (sin datos de la persona) en la sección «Sin comprobar» de la spec y borrar el escenario temporal.

### Task 2: Las tres rutas

**Consumes:** todo lo que produce la tarea 1.

**Files:** ninguno del repositorio; escenario 8948940.

- [ ] **Step 1: Respaldo.** Menú del escenario → **Export blueprint**. Guardarlo fuera del repositorio.
- [ ] **Step 2: Router** entre *Watch Events* y *HTTP entrada*. Condiciones sobre `messages[]`:

  | Etiqueta | Condición |
  |---|---|
  | `Solo texto` | `Type` = `text` **y** `Sender` Exists (la actual, sin cambios) |
  | `Sin número` | `Type` = `text` **y** `Sender` Does not exist **y** `from_user_id` Exists |
  | `Número compartido` | `Type` = `contacts` **y** origen = `contact_request` (ruta del campo anotada en la tarea 1) |

- [ ] **Step 3: HTTP de «Sin número».** Mismo URL, llave y JSON de la tarea 1; `recipient` = `from_user_id` del evento. *Skip* como manejador.
- [ ] **Step 4: HTTP de «Número compartido».** `type` = `text`, `recipient` = el identificador anotado en la tarea 1, cuerpo: `¡Gracias! Ahora escríbenos de nuevo tu mensaje (si tienes código de cotización, inclúyelo).` *Skip* como manejador.
- [ ] **Step 5: Guardar** y confirmar que el escenario sigue **Active**. Si Make pide procesar la cola, preguntar antes a la dueña.
- [ ] **Step 6: Comprobar** y anotar cada resultado:

  | Caso | Esperado en History |
  |---|---|
  | «hola» desde el número de la dueña | Ruta `Solo texto`, igual que antes |
  | Texto de una persona sin número | Ruta `Sin número`; *HTTP entrada* no corre |
  | Toca el botón | Ruta `Número compartido`; llega la confirmación |
  | Aviso de entregado, o imagen | Ninguna ruta; en verde |
  | Tarjeta de contacto enviada a mano | Ninguna ruta; en verde |
  | Texto sin número dos veces | Dos solicitudes; escenario *Active* |
  | `recipient` inválido puesto a propósito, y luego restaurado | *Skip*; escenario *Active* |

  Los casos que necesitan una persona sin número y no se puedan repetir (la afectada ya compartió el suyo) se anotan como **no probados**, no como aprobados.

- [ ] **Step 7: Revertir si falla** el caso «hola»: importar el blueprint del paso 1.

### Task 3: Guía

**Files:**
- Modify: `docs/make-paso-a-paso.md` (paso 3 «Filtro», paso 10 diagrama, tabla de problemas)

- [ ] **Step 1: Paso 3.** Reemplazar el filtro único por la tabla de tres rutas, los dos HTTP, la llave `carsystem-meta-token` y el *Skip*, con lo que se vio en las tareas 1 y 2.
- [ ] **Step 2: Problemas.** Agregar: «Alguien escribe y no recibe respuesta: revisar si el evento trae `from`» y «El escenario se apagó con `invalid_grant` en `Carsystem correo`: reautorizar la conexión; ningún manejador de error lo evita».
- [ ] **Step 3: Comprobar.** `grep -n 'from_user_id\|invalid_grant' docs/make-paso-a-paso.md` muestra las dos secciones.
- [ ] **Step 4: Commit,** solo si la dueña lo pide: la spec, este plan y la guía.
