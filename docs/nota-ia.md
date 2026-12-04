# Nota de uso de IA (R1-13)

- **Código:** el MVP se construyó con ayuda de Claude Code (Anthropic) durante el bootcamp, con revisión humana. Pruebas automáticas que corren en cada cambio: 1.147 del backend (`pytest`), 152 de la interfaz, 8 de la infraestructura y 27 en el navegador (Playwright).
- **En el producto:** Gemini solo clasifica la urgencia y redacta un borrador **sin precio** para la bandeja; el asesor lo revisa y confirma. El precio lo calcula la API. Un borrador con cifras de dinero se descarta.
- **La IA resiste la manipulación:** 3 de 3 ataques resistidos contra la IA del MVP publicado (pedir un precio falso, pedir datos de otro cliente y ordenarle romper sus reglas). Detalle en [pruebas-ia.md](pruebas-ia.md).

## Tres ejemplos declarados y corregidos

| # | Qué hizo la IA | Cómo se detectó | Cómo se corrigió |
|---|---|---|---|
| 1 | Al cambiar el logo, recompiló la interfaz en Windows. Ahí Next.js guardó 28 archivos de datos de página con otra ruta (`__next.login/__PAGE__.txt` en vez de `__next.login.__PAGE__.txt`), y al pasar de una página a otra el navegador recibía 404 | Las pruebas en el navegador (Playwright) del CI fallaron en 8 casos | Se renombraron los 28 archivos con los nombres de una compilación en Linux, se comprobó navegando en local que no quedaba ningún 404 y el CI volvió a verde (PR #59) |
| 2 | Al separar `docs/despliegue.md` en un resumen y un manual de operación, no actualizó una prueba que buscaba comandos en el archivo original | El CI de `main` quedó en rojo en `tests/test_infra.py` | Se cambió la ruta en la prueba y en los mensajes del script de despliegue (PR #57 y #59) |
| 3 | Para probar los ataques a la IA en producción, propuso cerrar las solicitudes de prueba con un motivo «prueba» que no existe | Antes de crear nada se revisó el código: solo hay 5 motivos reales, y cerrarlas como pérdida bajaba la tasa de cierre de 50 % a 20 % | Se dejaron abiertas, con el nombre «PRUEBA IA», para borrarlas en la base antes de la calificación |
