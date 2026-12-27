# Fase 2.2.2-A — gobernanza Git

**INCONCLUSO_NO_CONSOLIDAR.** Esta unidad entrega el control de cambios. El
instrumento sigue en el estado archivado por 2.2.1. No se ejecutó la prueba live
ni se reinició la campaña. Para reproducir P221-01..08 faltan la auditoría
independiente 2.2.1, su ZIP y el mandato 2.2.2 original; las trazas sanitizadas
publicadas no los reemplazan. El material crudo del piloto previo sí se
localizó y se usó únicamente en el replay offline del controlador.

## Inventario previo

`git ls-remote`, `git merge-base` y `git rev-list --left-right --count`
confirmaron `main` en `80ed845704694f966a61ca59a4f3f2c0ba1fb9c4` y la cadena
`241e3242 → 15122293 → 8cbac576`, 10 commits adelante y 0 detrás de `main`.
`git worktree list --porcelain` y `git status --porcelain=v1
--untracked-files=all` mostraron 17 worktrees previos, 15 limpios. El original
contenía tres entradas sin rastrear y el baseline 2.1 dos mapas modificados.
La rama local 2.1 en `884e6efe` tenía un commit exclusivo local y dos exclusivos
remotos; no se ajustó. Con autorización de Nicolás se creó un worktree
separado en `8cbac576f2b5e0e193d857ecc1741238bca35def`, árbol
`b51bb281b4281f9a8ae32e253823b43b8db06ad1`, limpio y en la rama aprobada.

`gh pr list --state open`, `gh api repos/Iosanrriu/DEStack/branches/main`,
`.../branches/main/protection` y `.../rules/branches/main` no mostraron PR
abiertos ni protección activa. Propuesta para `main`: exigir PR, checks
requeridos y aprobación independiente, bloquear force-push y borrado, y
acordar excepciones antes de habilitarlas. CI y el control local no sustituyen
esa configuración.

## Reproducción del control

Con las refs remotas actualizadas, el plan aprobado se proporciona fuera del
checkout al invocar `python -B controls/change_gate.py preflight <plan>`.
En el primer uso se ejecutó una copia del control fuera del checkout, desde el
worktree autorizado, antes de editarlo. Cada plan delimita una unidad de un
commit de fuente que contiene el plan y su delta. Después, `record <plan>`
comprueba ese commit y escribe el registro de evidencia para un segundo commit
que sólo contiene el registro. El control local exige el recibo de preflight
del mismo worktree. La aprobación del plan corresponde al operador; los
controles locales se pueden eludir y no certifican el origen físico de un PR.

Rechazos y positivos en repositorios temporales reales:

```text
python -B -m unittest discover -s tests -p test_change_gate.py
```

CI usa el SHA del evento y el branch/base del PR cuando corresponda. Antes
de verificar la evidencia, hace checkout exacto del commit de fuente, padre
del commit publicado. `verify --help` documenta la misma interfaz fuera de CI.
El registro liga base, fuente, árbol, alcance, blobs y `git diff --check`;
los jobs `test` y `phase2-221-offline` siguen ejecutando las regresiones del
repositorio y del instrumento previo.

## Reproducción histórica sin inferencia

Se ejecutaron los comandos de [reproducción 2.2.1](../phase2-221/REPRODUCE.md)
usando los worktrees congelados existentes y rutas de salida nuevas:

| Fuente | Comandos | Observado |
|---|---|---|
| Evidencia v1 `15122293`; programa `baseline.py` de `cd04e132` | G0, comando `baseline.py` con ZIP, mandato, proyecciones y lock v1 existentes | A22-01..07 reproducidos; SQL 63/63, trazas 63/63, caracterizaciones 3/3, negativos 7/7, 36 proyecciones y 15 hashes; lock, matriz, métricas y negativos coinciden en bytes. |
| `cd04e13273bb9952278d9ab3b7906ac1076414fe` | G1, `contract_checks`, `offline`, `validate_report` contra la evidencia 2.2.1 | BN 702/702, R10 5/5, históricos 42/42, mutantes 4/4; controles offline 63/63. Los dos JSON coinciden byte a byte con el archivo. |
| Mismo `cd04e132`, lock, paquete y crudos del piloto previo | G3–G5, dos `replay` con revisión y `audit_pilot.py`; sin `freeze` ni `run_trials` | Un intento regraduado, dos salidas idénticas. El resumen causal coincide byte a byte con el [archivo](../phase2-221/pilot-instrument-gap.json): `FAIL` del grader congelado, `INCONCLUSIVE` de la corrida. |

Los siguientes RED del piloto se observaron en ese replay. No se asignan IDs
P221 sin la auditoría que los define. Los controles de instrumento son propuestas
pendientes, no resultados GREEN.

| RED observado | Causa en la fuente congelada | Invariante y prueba pendiente |
|---|---|---|
| CLI y API: 29/29 identidades ligadas al mismo mensaje, 12 posiciones distintas dentro de mensajes | `run_trials.py:135` trata el orden de entrega de dos transportes como prueba de identidad | Reconciliar por identidad de llamada y mensaje; una permutación válida conserva identidad y una precedencia crítica no demostrada impide aprobar. |
| `read .` completo queda con alcance desconocido | `capture.py:103–107` aplica el resultado de un reconocedor de lecturas de archivo también a directorios | Acotar el acceso por objeto y ruta canónica antes de acreditar contenido; aceptar un directorio local permitido y rechazar uno externo incluso vacío. |
| Dos lecturas Pstack requeridas por la ruta de reparación se marcan impertinentes | `trace.py:87,135–137` mantiene un conjunto autorizado separado de la ruta efectiva | Resolver pertinencia desde una autoridad versionada; aceptar la ruta aprobada y rechazar un principio fuera de ella. |

## Integración posterior

El control Git, su prueba y la conexión a CI son candidatos a un PR limpio
desde `main`, con plan y checks del árbol que se integraría. Los controladores
2.2/2.2.1, las proyecciones de ensayo, la variante SQL y los reportes históricos
siguen siendo experimentales o evidencia de archivo. Una revisión independiente
debe seleccionar el delta antes de pedir aprobación a Nicolás; esta rama no
es una propuesta de merge por ascendencia.
