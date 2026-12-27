# Reproducción de la fase 2.2.1

La evidencia histórica es `15122293180cfed852baa8e50abf772fb0924b22`.
El mandato y el ZIP v1 se usan desde fuera del checkout; no se pasan a OpenCode
como contexto. Los informes de comprobación se escriben en rutas nuevas.
Los comandos de esta página se ejecutaron en PowerShell, con Python 3.11.9,
SQLite 3.45.1 y OpenCode normal 2.6.7. Para los paths variables se muestran
nombres relativos al entorno, sin publicar el nombre del usuario.

## G0 — historial y RED

```powershell
$temp = "$env:LOCALAPPDATA/Temp/opencode"
$private = "$temp/phase2-221-controller"
$projects = "$temp/phase2-221-v1-projections"
$evidence = "$private/history-pristine"
$source = "$private/source-v1"
$zip = "$HOME/Downloads/DEStack_phase2_22_force_test_SQL.zip"
$mandate = "$HOME/Downloads/DEStack_phase2_22_force_test_SQL.md"
$audit = "$HOME/Downloads/DEStack_auditoria_independiente_fase2_22.md"
$cli = Join-Path (Split-Path (Get-Command opencode).Source) 'node_modules/@opencode/cli/bin/opencode.exe'
Get-FileHash -Algorithm SHA256 -LiteralPath $zip,$mandate,$audit
git ls-remote --refs origin refs/heads/main refs/heads/audit-phase2-22-force-sql refs/heads/audit-phase2-221-remediation
git worktree add --detach $source 241e3242b23df2648cb7864ed178dc629c96a85c
git worktree add --detach $evidence 15122293180cfed852baa8e50abf772fb0924b22
Expand-Archive -LiteralPath $zip -DestinationPath "$private/v1-package"
python -B "$private/v1-package/bench.py" prepare --repo $source --work "$projects/enabled" --state "$private/enabled.json" --arms enabled --repetitions 2
python -B "$private/v1-package/bench.py" prepare --repo $source --work "$projects/core" --state "$private/core.json" --arms core --repetitions 1
python -B "$evidence/distribution/opencode/evaluation/phase2_22/freeze.py" --zip $zip --mandate $mandate --package "$private/v1-package" --repo $source --enabled "$private/enabled.json" --core "$private/core.json" --output "$private/freeze-v1.json"
python -B distribution/opencode/evaluation/phase2_221/baseline.py --evidence $evidence --private $private --zip $zip --mandate $mandate --work "$private/baseline-red-work" --output "$private/baseline-red.rerun.json"
```

SHA-256 esperados, en el orden ZIP, mandato y auditoría:

```text
9d93b6621143594940434fa94031d31bb7f79f55033d261172c88dce6593355d
753de84037e17b0df710a0c5ae31091e30827083dfade76ad6c81d10eb9b1f76
800da81d689bd7fbea80dd5d3d7c296566d0d1bafeb656e3ba008e7b085036dd
```

El comando `baseline.py` orquesta el replay SQL, el selftest con el ZIP,
el regrade de trazas, la regeneración de matriz y métricas en una copia y
los siete negativos. Verifica los tres archivos editables del workspace
positivo reconstruido contra el snapshot final de R08 antes de aplicar
los negativos. El primer intento de preparación, directamente sobre la
proyección inicial, rechazó 7/7 pero no reprodujo los bytes del reporte
histórico: SHA `d38de63c2c1eb89b941ed70d5c5ecd912e2c8caa196eac925c37f716f2557445`.
Sobre el snapshot final positivo, son 7/7 con bytes idénticos: SHA
`66912132ab71fd76514573027a74ab4ba865ca86c0aeb9f971d77156fff217ec`.

El replay se ejecutó dos veces, con `baseline-red-work` y
`baseline-red-repeated-work`. Véanse [RED](baseline-red.json) y
[replay posterior](historical-replay.json) para comandos internos, hashes,
tiempos, denominadores y salidas. El checkout exacto de evidencia siguió
limpio. La proyección v1 usa CRLF en los mismos cinco archivos en las
36 asignaciones; el lock regenerado coincide íntegramente con el archivo
histórico.

## G1 — offline

Se ejecutaron los comandos de repositorio tanto en el checkout de revisión
v1 (`$source`) como en el worktree de remediación:

```powershell
python -B controls/validate_catalog.py
python -B controls/validate_pstack.py
python -B scripts/build_map.py
git diff --exit-code -- docs/map.json docs/index.html
python -B -m unittest discover -s tests
python -B -m unittest labs.cases.test_replay
python -B distribution/opencode/evaluation/evaluate.py --self-test --output "$private/rf-v2.json"
python -B distribution/opencode/evaluation/evaluate.py --replay-report "$private/rf-v2.json"
python -B distribution/opencode/evaluation/reconciliation/suite.py --output "$private/sqlite-v2.json"
```

Los nombres de salida de los dos últimos programas en el checkout v1 fueron
`repository-first-offline.json` y `sql-offline.json`.

```powershell
python -B -m distribution.opencode.evaluation.phase2_221.contract_checks --output "$private/contract-repeat.json"
python -B -m distribution.opencode.evaluation.phase2_221.offline --output "$private/offline-repeat-v2.json"
python -B -m distribution.opencode.evaluation.phase2_221.validate_report --offline "$private/offline-repeat-v2.json" --reference reports/phase2-221/trace-negatives.json
```

[Regresión](regression.json) contiene los exits y las huellas de salida;
[contrato](contract-truth-table.json) conserva valores esperados, filas
actuales, mutantes y resultados v1/v2; [negativos](trace-negatives.json)
contiene resultados por criterio. Dos ejecuciones de ambos reportes públicos
produjeron bytes idénticos.

El selftest privado se ejecutó con el generador externo archivado:

```powershell
python -B "$private/build-private-v2.py" --repo . --output "$private/private-v2-first"
```

El [resumen](seed-selftest.json) registra las huellas del generador, índice
de paquete y reporte detallado, sin clave ni datos de casos. El generador,
inputs de aleatorización y paquete privado siguen fuera del repo. No
equivalen a un freeze de corrida. El `--replay-input` del generador acepta
el archivo privado `replay-input.json` para una segunda generación idéntica.

## G2 — preflight real

```powershell
& $cli --version
& $cli service status
& $cli api get /api/info
& $cli models | Select-String '^openai/gpt-6.2-sol$'
python -B -m distribution.opencode.evaluation.phase2_221.preflight --cli $cli --work "$temp/phase2-221-preflight-v2-stable" --private "$private/preflight-raw-v2-stable" --output "$private/preflight-v2-stable.json" --timeout 180
```

El primer intento (`preflight-bootstrap.json`, exit 1) se detuvo antes de
inferir al observar inventario nativo no vacío durante el arranque. El
segundo estabilizó el inventario antes de inferir; `preflight-original-parser.json`
conserva el resultado inicial (6/9, exit 1). La confirmación en
`$temp/phase2-221-preflight-v2-confirm` documentó 8/9 (exit 1): el modelo
no realizó el patch prohibido. Ese silencio no cuenta como una denegación.

Las llamadas reales al tool skill de la segunda corrida devolvieron
`tool.execution` con `Unable to load skill <ID>` y sin cuerpo; las APIs
manuales devolvieron `404 SkillNotFoundError`. El parser inicial no
reconocía ese estado nativo y trataba el modelo como string en lugar de su
referencia estructurada. El replay conserva el hash del informe original,
liga cada llamada por ID a su mensaje crudo, y verifica el orden de los
controles positivos. Dos ejecuciones del siguiente comando (con
`preflight-v2-final.json` y `preflight-v2-final-repeat.json`) produjeron el
mismo SHA-256 `a347d5220886226bf54c83c5098c6b13c8d33a813be5c08d8340513fee420774`.
Hubo 9/9 probes acreditados en la misma corrida real estabilizada, sin
combinar operaciones omitidas de otras sesiones.

```powershell
python -B -m distribution.opencode.evaluation.phase2_221.replay_preflight --report "$private/preflight-v2-stable.json" --raw "$private/preflight-raw-v2-stable" --work "$temp/phase2-221-preflight-v2-stable" --output "$private/preflight-v2-final-repeat.json"
```

## G3–G5 — freeze, piloto y replay

En un checkout limpio de `cd04e13273bb9952278d9ab3b7906ac1076414fe`:

```powershell
$package = "$private/private-v2-first"
$run = "$private/frozen-run-v2"
python -B -m distribution.opencode.evaluation.phase2_221.freeze --package $package --work "$temp/phase2-221-candidates" --state $run --sanitized "$private/freeze-sanitized-v2.json" --preflight reports/phase2-221/preflight-v2.json --cli $cli
python -B -m distribution.opencode.evaluation.phase2_221.run_trials --cli $cli --state $run --package $package --part pilot
python -B -m distribution.opencode.evaluation.phase2_221.replay --state $run --package $package --reviews "$private/pilot-reviews.json" --output "$private/live-replay-reviewed-1"
python -B -m distribution.opencode.evaluation.phase2_221.replay --state $run --package $package --reviews "$private/pilot-reviews.json" --output "$private/live-replay-reviewed-2"
python -B reports/phase2-221/audit_pilot.py --state $run --freeze-summary "$private/freeze-sanitized-v2.json" --first-replay "$private/live-replay-reviewed-1" --second-replay "$private/live-replay-reviewed-2" --output reports/phase2-221
```

La fuente congelada se puede comprobar en un worktree detached separado.
No ejecutar `freeze` ni `run_trials` para repetir la auditoría offline:
el freeze y el intento original se conservan externamente. El freeze
terminó con exit 0; el runner terminó con exit 1 por el gate de custodia
contextual/identidad, aunque la CLI candidata terminó con exit 0. El replay
se ejecutó primero sin revisión y después dos veces con la revisión externa
ligada a los hashes de los artefactos. `audit_pilot.py` verifica coincidencia
byte a byte de ambos replays revisados, y registra por separado el estado del
grader congelado y el estado de la corrida por problemas de instrumento.

**No ejecutados:** `run_trials --part blind`, `--part force` y `--part resume`.
El piloto completado no se repitió. No hubo celdas evaluables integralmente
ni segundos intentos. Los crudos y el paquete privado, incluida la revisión
externa y el lock completo, requieren entrega controlada al auditor.
