# Meta · Número de prueba de WhatsApp, paso a paso

**Mesa A-11 · 1 de diciembre de 2026.** Lo hace **una sola persona**: la que orquesta. Tiempo: 30 a 45 minutos. Al final tendrás el número de prueba gratuito de Meta, los celulares del equipo autorizados para escribirle y los datos que pide Make.

---

> **Adaptada a este repositorio (2026-12-02).** El número va en AWS (SSM), no en Render. **Probada el 2 de diciembre de 2026** con un portafolio ya existente y la conexión que inicia sesión con Meta. No se probaron la creación de un portafolio nuevo ni el token permanente del paso 6.3. Meta cambia los nombres de sus menús: si no encuentras uno, busca la misma función.

## Antes de empezar

- Una **cuenta de Facebook personal real**, con correo y celular confirmados. Las cuentas recién creadas o sin verificar suelen quedar bloqueadas en el registro de desarrollador.
- Tu **celular con WhatsApp** a mano, y los **números de WhatsApp de los dos vendedores** (con indicativo, por ejemplo `57 300 123 4567`).
- Un computador con navegador. Mejor en Chrome, con la sesión de Facebook abierta.

---

## Paso 1 · Registrarte como desarrollador de Meta (5 min)

1. Entra a **developers.facebook.com** e inicia sesión con tu Facebook.
2. Arriba a la derecha, **Get started** (Empezar). Si ya ves **My Apps** (Mis apps), ya estás registrado: salta al paso 2.
3. Acepta las condiciones → **verifica tu cuenta** con el código que llega por SMS o correo.
4. Cuando pregunte tu rol, elige **Developer** (Desarrollador) → **Complete registration**.

---

## Paso 2 · Crear la app (5 min)

1. **My Apps → Create App**.
2. **App name:** `Carsystem MVP` · **App contact email:** tu correo → **Next**.
3. **Use case** (caso de uso): elige **«Connect with customers through WhatsApp»** (Conectar con clientes por WhatsApp) → **Next**.
4. **Business portfolio** (portafolio empresarial):
   - Si ya tienes uno, elígelo.
   - Meta limita cuántos portafolios puede crear una cuenta. Si ya no te deja crear otro, reutiliza uno existente; no borres uno que esté en uso.
   - Si no, **Create a business portfolio**: nombre `Carsystem Mesa A-11`, tu nombre y tu correo → crear.
5. Revisa el resumen → **Create app**. Si te pide tu contraseña de Facebook, escríbela.

---

## Paso 3 · Activar WhatsApp y el número de prueba (5 min)

1. Dentro de la app, en **Quickstart** (Inicio rápido) → **Start using the API**.
2. Si en **API Setup** te pide conectar una cuenta de WhatsApp: **Create a WhatsApp Business account** (Meta crea una de prueba).
3. En **API Setup** (en la interfaz en español, **Paso 1. Pruébalo**) verás:
   - **From:** el **número de prueba** que Meta te asigna (suele ser un número de Estados Unidos, +1 555…).
   - Debajo, el **Phone number ID** y el **WhatsApp Business Account ID**.

   El perfil del número de prueba (nombre y foto) no se puede editar. Para reconocerlo, guárdalo en los contactos del celular con su nombre y logo.

**Anota estos 3 datos** (no son secretos, pero tampoco van al repositorio):

| Dato | Dónde se usa | Valor |
|---|---|---|
| Número de prueba, **solo dígitos** (por ejemplo `15551234567`) | `WHATSAPP_NUMERO` en SSM y el botón `wa.me` | |
| Phone number ID | Make, si lo pide | |
| WhatsApp Business Account ID | Make, si lo pide | |

---

## Paso 4 · Autorizar los celulares del equipo (10 min)

El número de prueba **solo conversa con hasta 5 números autorizados**. Si un número no está en la lista, Meta no le entrega los mensajes.

1. En **API Setup**, en el campo **To** → **Manage phone number list** (Administrar lista).
2. **Add phone number** → elige **Colombia (+57)** → escribe el número **sin el 0 y sin espacios**.
3. Llega un **código por WhatsApp** a ese celular → escríbelo → **Verify**.
4. Repite para:

| # | Quién | Para qué |
|---|---|---|
| 1 | Tú (quien orquesta) | Probar como cliente |
| 2 | Vendedor 1 | Probar como cliente y ver el flujo |
| 3 | Vendedor 2 | Igual |
| 4–5 | Libres | Otro integrante, o un número del jurado si lo deja en el formulario |

> Los códigos de los vendedores llegan a **sus** celulares: pídeles que te los dicten en el momento.

---

## Paso 5 · Mensaje de prueba (2 min)

1. En **API Setup**: **From** = el número de prueba · **To** = tu número.
2. Clic en **Generate access token**. Es temporal y solo sirve para esta prueba, pero es un secreto: no lo muestres en capturas.
3. **Send message**. Te llega a WhatsApp el mensaje `hello_world` de Meta.
4. **Respóndele desde tu celular** (por ejemplo «hola»). Eso abre la conversación por 24 horas, lo mismo que pasa cuando un cliente escribe primero.

✅ Si te llegó `hello_world`, Meta está listo.

> Si no llega: revisa que tu número esté en la lista del paso 4 y que lo escribiste con +57 y sin el 0.

---

## Paso 6 · Conectar Meta con Make (10 min)

1. En **Make → Connections → Create a new connection → WhatsApp Business Cloud**.
2. Elige el tipo de conexión que inicia sesión con Meta (Facebook) → inicia sesión con la **misma cuenta** → en la ventana de permisos:
   - Elige el **portafolio** `Carsystem Mesa A-11`.
   - Elige la **cuenta de WhatsApp de prueba** y el **número de prueba**.
   - **Continue / Guardar**.

   Make puede crear otra cuenta de WhatsApp en el portafolio (en la prueba, «… - Make») y vincularle el mismo número. Es normal: no la borres.
3. **Si Make, en cambio, te pide un token y los IDs** (conexión «legacy»):
   - **No uses** el token del paso 5: vence en 24 horas.
   - Crea un token permanente:
     1. Entra a **business.facebook.com/settings** → **Users → System users** (Usuarios del sistema) → **Add** → nombre `make-carsystem` → rol **Admin**.
     2. Selecciónalo → **Assign assets** (Asignar activos):
        - **Apps** → `Carsystem MVP` → **Manage app** (control total).
        - **WhatsApp accounts** → la de prueba → **Manage WhatsApp Business accounts** (control total).
        - **Assign assets**.
     3. **Generate token** → elige la app → permisos **`whatsapp_business_messaging`** y **`whatsapp_business_management`** → vencimiento **Never** (nunca) → **Generate**.
     4. **Copia el token una sola vez** y pégalo directo en Make, junto con el **Phone number ID** y el **WhatsApp Business Account ID** del paso 3. No lo guardes en el repositorio ni lo mandes por chat.

---

## Paso 7 · Que los mensajes lleguen a Make: el webhook (10 min)

Esto se hace mientras creas el módulo **Watch Events** en Make (paso 2 de [make-paso-a-paso.md](make-paso-a-paso.md)).

1. En Make: **Watch Events** → **Add** webhook → nombre `carsystem-whatsapp` → conexión del paso 6 → **Save**.
2. **Si Make lo registra solo en Meta**, no tienes que hacer nada más. Pasa a la verificación.
3. **Si Make te muestra una URL y un «verify token»**:
   1. En developers.facebook.com → tu app → menú **WhatsApp → Configuration**.
   2. En **Webhook** → **Edit**: pega la **Callback URL** y el **Verify token** de Make → **Verify and save**.
   3. Más abajo, en **Webhook fields** → **Manage** → activa **`messages`** → **Done**.

✅ **Verificación:**
1. En Make, clic derecho en **Watch Events** → **Run this module only**.
2. Desde tu celular, escribe al número de prueba: `Hola, quiero continuar con mi cotización COT-XXXXX`.
3. El módulo de Make muestra una burbuja con **1**: el mensaje llegó. Sigue con el paso 3 de [make-paso-a-paso.md](make-paso-a-paso.md).

---

## Paso 8 · Llevar el número a la API y a la web

1. Cargue el número (solo dígitos) en SSM. El valor se escribe cuando el comando lo pide y no queda en el historial:

   ```bash
   read -rsp "WHATSAPP_NUMERO: " VALOR && printf %s "$VALOR" | aws ssm put-parameter --region us-east-2 --name /carsystem/prod/app/WHATSAPP_NUMERO --type SecureString --overwrite --value file:///dev/stdin; unset VALOR
   ```

   **No** ejecute `cargar-secretos.sh` para esto: con `--forzar` rota todos los secretos. El mismo comando sirve para `MAKE_WEBHOOK_URL` y `VENDEDOR_n_*`, cambiando el nombre.
   El servidor lee SSM **solo al arrancar**. Cuando haya cargado todos los valores, reemplace los servidores (el anterior atiende hasta que el nuevo pase sus comprobaciones):

   ```bash
   aws autoscaling start-instance-refresh --region us-east-2 --auto-scaling-group-name carsystem-api --preferences '{"MinHealthyPercentage":100,"MaxHealthyPercentage":200,"InstanceWarmup":420}'
   ```

   Si además va a publicar una versión nueva, no hace falta: *Desplegar* ya reemplaza los servidores.
2. El enlace «escríbanos por WhatsApp» de la web queda así: `https://wa.me/15551234567?text=Hola, quiero continuar con mi cotización COT-XXXXX` (lo arma la API, solo en cotizaciones con precio).
3. Agrega el número de prueba a tus **contactos** con el nombre «Carsystem (prueba)», para reconocerlo en el chat.

---

## Problemas frecuentes

| Síntoma | Qué hacer |
|---|---|
| No me deja registrarme como desarrollador | Confirma el celular y el correo en tu Facebook; si la cuenta es muy nueva, usa la de otra persona del equipo con una cuenta antigua |
| No me deja crear el portafolio empresarial | Mismo motivo; prueba desde **business.facebook.com → Crear cuenta** y vuelve al paso 2 |
| No llega el código de verificación al celular | Revisa el número (+57, sin 0); espera 1 minuto y pide **Resend**; el celular debe tener WhatsApp activo |
| `hello_world` no llega | El número no está en la lista del paso 4 |
| Error **131030** («recipient not in allowed list») en Make | El cliente que escribe no es uno de los 5 números autorizados. Sin manejador de error, Make además desactiva el escenario ([paso 9 de Make](make-paso-a-paso.md#paso-9--manejo-de-errores-para-que-el-cliente-nunca-quede-sin-respuesta)) |
| Make envía «bien», pero el mensaje no llega | Pasaron más de 24 h desde el último mensaje de esa persona; que vuelva a escribir primero |
| Watch Events se queda «esperando datos» | Falta suscribir **`messages`** en *Webhook fields* (paso 7.3), o escribiste desde un número no autorizado |
| Watch Events sigue sin recibir nada, con `messages` suscrito | Crea otro webhook en el módulo (paso 2 de [make-paso-a-paso.md](make-paso-a-paso.md)) |
| Los mensajes muestran dos chulos (✓✓), pero ya no llegan a Make | Reinicia el webhook y el escenario ([paso 10 de la guía de Make](make-paso-a-paso.md#si-el-escenario-está-activo-pero-no-llegan-mensajes)) |
| La conexión de Make dejó de funcionar al día siguiente | Usaste el token temporal; crea el token permanente del paso 6.3 |

---

## Al terminar el bootcamp (después del 12 de diciembre)

1. En Make: apagar el escenario y borrar la conexión de WhatsApp.
2. En la app de Meta: **WhatsApp → Configuration** → quitar el webhook; en **API Setup** → quitar los números autorizados.
3. Si creaste el usuario del sistema: **revocar el token** o borrar el usuario.
4. Opcional: **App settings → Basic → Delete app**.

---

## Fuentes (consultadas el 1 de diciembre de 2026)

- Meta · WhatsApp Cloud API, primeros pasos (crear la app con el caso de uso de WhatsApp, portafolio, número de prueba, token del usuario del sistema, ventana de 24 h): https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started
- WATI · Límites del número de prueba (máximo 5 destinatarios verificados, plantilla `hello_world`, sin método de pago): https://www.wati.io/en/blog/test-whatsapp-message-sends-safely/
- Make · Módulos de WhatsApp Business Cloud (destinatarios de prueba registrados, sin `+`): https://apps.make.com/whatsapp-business-cloud-modules
- Make · App de WhatsApp Business Cloud (conexión antigua con token temporal de 24 h): https://apps.make.com/whatsapp-business-cloud
