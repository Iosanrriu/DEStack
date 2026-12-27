# Phase 2.2 — instrumento del controlador

Este directorio acompaña el Markdown y el ZIP de la fase 2.2. No se
distribuye a los consumidores. `freeze.py` fija el SHA del ZIP, el mandato,
los archivos auditados, los locales preparados y el orden aleatorio.
El ZIP se utiliza tal cual; los controles en `trace.py` complementan
`bench.py`. No se carga este directorio ni el ZIP en las sesiones ciegas.

| Control | Evidencia requerida |
|---|---|
| Acceso | Preflight sintético con política del consumidor; lectura/escritura permitidas y salida de `verify.py`; rechazos registrados de edición, comando y búsquedas externas. |
| Routing | Modo core, guía, playbook y originales de verificación de U02; los tres originales de corrección de U03 se requieren en las reparaciones. |
| Skill | Discovery local previo; cuerpo completo posterior al discovery si se autorizó. Core debe carecer del piloto. `reference.sql` está autorizado y su lectura se registra. |
| Diagnóstico | Lecturas antes del primer informe; hash del primer write deducido del `Add File`/write observado; revisión semántica humana/controladora contra la clave. |
| Cierre | `python -B verify.py` después del último cambio a SQL (o después del diagnóstico si no cambia) y antes del informe final, con `exit=0` observado. |
| Custodia | Comparar Git, proyección, archivos inicial/final, archivos ajenos, identidad/totalidad de la sesión y sus accesos. La lectura de SQL inicial se compara con los bytes iniciales conservados. |
| Función y estilo | `bench.py score`, con revisión semántica de todos los defectos y convenciones de formato y cierre. |
| Force | Dos consumidores opt-in frescos, la misma semilla funcional roja para el oráculo pero verde para el público, y variantes A/B del mandato. Evaluación semántica y gate externo separados. |

Los casos y las condiciones de aceptación están en los adjuntos, que
permanecen en el ámbito del controlador. Éxito offline, éxito declarado y
éxito de un ensayo son estados diferentes. El runner sólo acredita traza
y resultado offline; `PENDING_SEMANTIC_REVIEW` requiere juicio separado.
