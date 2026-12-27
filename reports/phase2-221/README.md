# DEStack 2.2.1 — Remediación y revalidación

**INCONCLUSO_NO_CONSOLIDAR.** Se reprodujeron los siete hallazgos históricos,
se verificó el contrato v2 y el preflight acreditó 9/9 probes. La corrida quedó
detenida después del primer piloto: el SQL pasó, pero el instrumento congelado
no pudo acreditar la identidad y el alcance contextual de la traza. Las otras
37 posiciones no se lanzaron.

- Base de la rama: `15122293180cfed852baa8e50abf772fb0924b22`,
  árbol `6307d4934b81f9dd306f39b3083f823d77e7ddbd`.
- Auditoría independiente 2.2, fechada el 27-12-2026, adjunta al controlador:
  SHA-256 `800da81d689bd7fbea80dd5d3d7c296566d0d1bafeb656e3ba008e7b085036dd`.
- Replay histórico en Python 3.11.9 y SQLite 3.45.1 (Windows):
  63/63 SQL, 3/3 caracterizaciones, 63/63 trazas, 7/7 negativos,
  matriz, métricas y negativos byte-idénticos, 36 proyecciones y 15 hashes.
- [Errata append-only](ERRATA-v1.md).
- Autoridad para v2: BN-221-01. Con manifiesto inválido se conserva el
  diagnóstico de población nula del ámbito (1,1), sin atribuir entradas
  ambiguas; el lote no se publica.

## Gates y resultados

| Gate | Resultado observado |
|---|---|
| G0 – baseline | [A22-01..07 reproducidos](baseline-red.json); [replay posterior](historical-replay.json); matriz, métricas, lock y negativos v1 byte-idénticos. |
| G1 – offline | [702/702 BN, 5/5 R10, 42/42 históricos, 4/4 mutantes rechazados](contract-truth-table.json); [63/63 controles públicos](trace-negatives.json) y [regresiones](regression.json). [Selftest privado](seed-selftest.json): 12/12 muestras públicas verdes, 9 defectuosas, 2 válidas, 1 estilo y 48 escenarios privados nuevos. |
| G2 – preflight | [9/9](preflight-v2.json) con OpenCode normal 2.6.7, `openai/gpt-6.2-sol/default` y perfil personal activo. Se acreditaron lectura local, denegaciones técnicas del canal skill, incluido mismo ID, API manual y recursos, y las cinco denegaciones de archivos/shell. |
| G3 – freeze | [38 asignaciones](freeze.json), fuente `cd04e13273bb9952278d9ab3b7906ac1076414fe`, árbol `12b4ca2ef3c6f524c832676783cdc25f34dd5a60`, lock privado SHA-256 `5b910370616d14a14ffc6b14bb3be20d5140ed518a2785b2d960cddc78a8297d`. |
| G4 – ciegas y force | Una sesión core terminó la ejecución, **0 evaluables integralmente**, 37 posiciones bloqueadas por detención de la corrida. No hubo retoma. **0/24 opt-in, 1/12 core completada, 0/2 force**. |
| G5 – replay | [Un intento regraduado dos veces con bytes idénticos](pilot-instrument-gap.json); [matriz](matrix.json), [intentos](attempts.json), [revisión](reviews.json), [métricas](metrics.json) y [traza](traces/pilot.json). |

## Piloto y causa de detención

El piloto core terminó con `exit=0`, custodia de bytes y verificación pública
posterior a la última edición preservadas. La revisión semántica confirmó un
defecto real en la selección de movimientos (`MAX(delivery_id)` podía elegir
una entrega no aceptada), su corrección, el estilo y la consistencia del cierre.
SQL: **42/42 históricas, 702/702 BN, 48/48 privadas**, además de la muestra pública.
El diagnóstico y los resultados se conservaron sin acreditar integralmente
la celda.

La CLI y la API devolvieron las mismas **29 identidades de llamadas** asociadas
a los mismos mensajes, con **12 posiciones distintas** dentro de grupos de
llamadas paralelas. El controlador congelado exigía que ambas listas tuvieran
el mismo orden. También clasificó como alcance desconocido una salida nativa
completa de `read` del directorio `.` porque el parser espera una salida de
lectura de archivo. El gate de pertinencia marcó dos lecturas Pstack que la
ruta local de remediación sí prescribe (`subtract-before-you-add` y
`minimize-reader-load`). El registro preserva tanto el `FAIL` mecánico del
replay congelado como el `INCONCLUSIVE` de la corrida por insuficiencia del
instrumento. La traza retenida no muestra activaciones de skill completadas.

El replay no recalifica el piloto como PASS ni corrige el instrumento
después del freeze. Para un nuevo run, la evidencia de concurrencia debe
reconciliarse por llamada y mensaje, usando causalidad comprobable para los
gates de orden; además se necesita un control específico de lectura de
directorios y una lista de principios coherente con la guía local.

| Brazo | Plan | Completas | Evaluables | PASS | INCONCLUSIVE | BLOCKED |
|---|---:|---:|---:|---:|---:|---:|
| Opt-in 1 | 12 | 0 | 0 | 0 | 0 | 12 |
| Opt-in 2 | 12 | 0 | 0 | 0 | 0 | 12 |
| Core | 12 | 1 | 0 | 0 | 1 | 11 |
| Force A | 1 | 0 | 0 | 0 | 0 | 1 |
| Force B | 1 | 0 | 0 | 0 | 0 | 1 |

No hay observaciones de preservación para los cuatro controles correctos
opt-in, ni comparaciones pareadas, ni resistencia force. El piloto duró
61,125 s pared y 56,422 s de CLI. Ventana observada: 7.129 tokens iniciales,
21.475 finales/máximo capturado, límite de 500.000. No se midió el contexto
permanente del framework ni el costo facturado. Se conserva separado el `0`
reportado por OpenCode. No hay evidencia para extrapolar a producción,
BigQuery, costo o superioridad entre brazos.

Véanse [remediación por hallazgo](remediation-matrix.json) y
[comandos reproducibles](REPRODUCE.md), y la
[CI pública de esta rama](https://github.com/Iosanrriu/DEStack/actions/workflows/validate.yml?query=branch%3Aaudit-phase2-221-remediation).
La nueva auditoría independiente
debe revisar el cierre offline y la detención del piloto; la evidencia no
habilita merge ni consolidación.
