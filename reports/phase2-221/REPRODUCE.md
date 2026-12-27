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

El artefacto sanitizado `preflight-v2.json` conserva las observaciones por
probe. Los outputs crudos de sesiones, APIs y contexto se conservan
privados. El primer intento se archivó como `preflight-bootstrap.json`.
