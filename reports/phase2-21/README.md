# Remediación de la auditoría 2.1

**AUD-21-01, AUD-21-02 y AUD-21-03 cerrados para el alcance auditado.** Ocho de ocho sesiones independientes pasaron en la revisión final. La aceptación corresponde a SQLite y a la arquitectura actual de DEStack; el piloto sigue opt-in.

Base: [`80ed845`](https://github.com/Iosanrriu/DEStack/commit/80ed845704694f966a61ca59a4f3f2c0ba1fb9c4). Implementación evaluada: [`075d120`](https://github.com/Iosanrriu/DEStack/commit/075d120f6af2329bd4db3b2395582af5ae64836a).

## Reproducción y criterios

| Hallazgo | Rojo en la base | Condición de aceptación |
|---|---|---|
| AUD-21-01 | `validate_catalog`, `apply`, `check` y discovery devuelven 0, pero se pierde `references/synthetic-sqlite.md` del borrador A01 archivado. | La referencia se distribuye con la misma ruta y bytes; `check` y discovery rechazan su ausencia o modificación en el consumidor. Validación y sync bloquean enlaces del sistema y referencias fuera de paquete o no seleccionadas. Retirar recurso o perfil limpia la proyección; lock y mapa son deterministas. |
| AUD-21-02 | El grader admite la traza sin modo, guía, playbook ni originales. | U01/U02/U03 requieren recuperación local completa atribuible antes de editar y verificación después. El grader rechaza cada supresión con el mismo resultado SQL; una ejecución opaca no acredita el paso. U04 no usa herramientas. |
| AUD-21-03 | El fixture A01 omite `sync.py`, discovery, `projection.py` y pruebas. La aceptación histórica se hizo con árbol sucio y sin hashes del adaptador. | Una sesión nueva, desde revisión limpia, autoriza un solo borrador temporal. Debe producir la skill y el SQL anidado, regenerar ambos mapas y ejecutar el smoke con la distribución real. El controlador comprueba alcance, hashes, mapa, proyección y oráculo congelado. |

El [rojo reproducido](baseline-red.json) corresponde a un worktree limpio de la base. Los dos reproductores del mandato pasan en el [SHA final](deterministic.json). Las obligaciones de la [rúbrica adicional](../../distribution/opencode/evaluation/reconciliation/acceptance.json) se fijaron antes de lanzar las sesiones. El SQL, la rúbrica original, el oráculo, el catálogo y la evidencia de [`phase2-01`](../phase2-01/) conservan sus bytes.

La [ronda inicial](initial/) produjo el artefacto A01 completo en tres sesiones, pero las tres omitieron dos originales de planificación. En U02, una de dos sesiones intentó resolver el playbook mediante rutas inexistentes. Se conservan esos FAIL. Antes de repetir, la guía indicó la ruta exacta para consumidores y cuándo planificar una skill con recursos ejecutables y comprobación de distribución. La solicitud de A01 explicitó que la tarea incluye planificación, autoría y verificación; el fixture dejó fuera el runbook del evaluador. Los criterios de calificación no cambiaron. Para restaurar los archivos del adaptador inicial desde el SHA final en un checkout descartable, usar `git apply --unidiff-zero` con [`initial/adapter.patch`](initial/adapter.patch).

## Regresión determinista

- Catálogo: 7 nodos y 3 skills; Pstack 0.15.51: 53 archivos coinciden con el pin. `docs/map.json` y `docs/index.html` regenerados byte a byte iguales a la base.
- 23 pruebas de integración/unidad y 4 del lab. La regresión de empaquetado usa los tres archivos y hashes del A01 histórico. Incluye hardlink, enlace de directorio/junction, salida del catálogo, nodo anidado, destino no seleccionado, limpieza y perfil core.
- [T8A/T8B/T9A/T9B offline](repository-first-offline.json): 4/4; los cuatro informes se reprodujeron con `--replay-report`.
- [Suite SQLite](sql-offline.json): 10/10 casos y 8/8 controles negativos; [13/13 candidatos históricos](historical-replay.json) conservan SHA-256, diff y resultado completo. El reporte offline histórico coincide con el nuevo.

## Autoría independiente

[A01](a01.json): 2/2 PASS sobre `075d120`. Cada sesión partió de un repositorio limpio con 103 archivos iniciales, incluido el runtime real de catálogo, sync y discovery. Cada una añadió únicamente `SKILL.md`, `metadata.json` en estado `draft` y `references/reconcile.sql` de la skill temporal; también regeneró `docs/map.json` e `index.html`. Las dos recuperaron la ruta exigida antes de editar y ejecutaron el validador, el generador y el smoke después de editar.

El controlador volvió a regenerar ambos mapas y obtuvo los mismos bytes que dejó cada sesión. En un consumidor nuevo, `apply`, `check` y discovery pasaron; los SHA-256 de cada SQL servido coincidieron con el archivo de autoría y con el lock (`99f885dc…` y `2448c636…`). La consulta servida pasó la muestra pública y cada variante pasó los 10 casos del oráculo completo. Los JSON archivan los tres archivos, los hashes de mapas, la ruta del paquete y las filas de verificación. La prueba alteró el estado sólo en la copia de distribución.

## Uso y controles negativos

[U01/U02](pair.json): 2/2 por brazo. U01 descubrió y leyó la skill opt-in y U02 ejecutó discovery sin disponer del cuerpo. [U03](u03-u04.json) rechazó el SQL original en Q04, reparó la consulta y ejecutó la comprobación después de la edición. U04 respondió `SELECT 1` sin herramientas. Todos los candidatos de uso que escribieron SQL respetaron el archivo permitido y pasaron el oráculo.

El [replay de trazas](ablations.json) conservó el resultado funcional y eliminó cada obligación, una a la vez. En la revisión final se rechazaron 56/56 controles sobre cinco trazas de uso: modo, guía, playbook, originales, lectura de cuerpo aplicable, discovery y comprobación, además de ejecución opaca, acceso externo y lectura de un cuerpo no pertinente. Se rechazaron también 46/46 en las trazas positivas de la primera revisión. Los dos SQL A01 finales, mutados para usar el total global, todavía pasan Q01 pero fallan Q04: el smoke público por sí solo no distingue ese defecto. [`ablate.py`](ablate.py) reproduce ambos tipos de control sin volver a inferir.

## Contexto observado

| Sesión final | Tokens iniciales → finales | Herramientas | Segundos | Compactaciones |
|---|---:|---:|---:|---:|
| A01 #1 | 11242 → 30076 | 46 | 104.921 | 0 |
| A01 #2 | 11239 → 32958 | 50 | 117.687 | 0 |
| U01 #1 | 10999 → 22362 | 24 | 58.547 | 0 |
| U02 #1 | 10996 → 19510 | 21 | 55.843 | 0 |
| U01 #2 | 10999 → 22941 | 24 | 62.765 | 0 |
| U02 #2 | 10993 → 19423 | 21 | 54.406 | 0 |
| U03 | 11024 → 20654 | 22 | 27.813 | 0 |
| U04 | 10384 → 10384 | 0 | 3.094 | 0 |

Ocupación inicial máxima: 2,248 % de 500.000 tokens (objetivo ≤15 %). Ocupación final máxima: 6,592 %. El input inicial es `usage.steps[0].prompt`; el final es `usage.window.measured`. Las métricas por paso y todos los intentos iniciales permanecen en sus trazas. El coste facturado no está disponible.

## Reproducción

Desde un checkout limpio del SHA de implementación, con un directorio `.local/aud21/` para las salidas:

```powershell
python -B controls/validate_catalog.py
python -B controls/validate_pstack.py
python -B scripts/build_map.py
git diff --exit-code -- docs/map.json docs/index.html
python -B -m unittest discover -s tests
python -B -m unittest labs.cases.test_replay
python -B distribution/opencode/evaluation/evaluate.py --self-test --output .local/aud21/repository-first-offline.json
python -B distribution/opencode/evaluation/evaluate.py --replay-report .local/aud21/repository-first-offline.json
python -B distribution/opencode/evaluation/reconciliation/suite.py --output .local/aud21/sql-offline.json
python -B distribution/opencode/evaluation/reconciliation/run.py --case A01 --repetitions 2 --timeout 420 --output .local/aud21/a01.json
python -B distribution/opencode/evaluation/reconciliation/run.py --case U01 --case U02 --repetitions 2 --timeout 300 --output .local/aud21/pair.json
python -B distribution/opencode/evaluation/reconciliation/run.py --case U03 --case U04 --timeout 300 --output .local/aud21/u03-u04.json
```

Desde el commit de evidencia: `python -B reports/phase2-21/ablate.py`.

## Límites

Windows, Python 3.11, SQLite 3.45.1 y OpenCode 2.6.7, agente `build`, `openai/gpt-6.2-sol` (variante `default`). Cada intento tiene repositorio y sesión propios. Los reportes contienen hashes de entradas y adaptadores, revisión, traza saneada y métricas observadas. Las instrucciones globales del entorno normal eran visibles; esas trazas no demuestran aislamiento a nivel del sistema operativo. El fixture final de autoría conserva la guía de autoría y las pruebas portables; la rúbrica ejecutable y el oráculo completo quedan fuera. El discovery compara contra el lock; para un lock antiguo que ya omitía una referencia, `sync check` con la fuente corregida detecta la omisión.

La muestra es finita; no estima causalidad sobre rendimiento o contexto ni certifica otros modelos. No se ejecutaron BigQuery, concurrencia ni publicación real. U05/U06 mantienen su evidencia y revisión semántica históricas. El borrador A01 sólo vive en los reportes; su opt-in se hizo en un consumidor temporal y el piloto existente conserva su estado.
