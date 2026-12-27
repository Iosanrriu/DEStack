# Reproducción desde los adjuntos

Requisitos: Git, Python 3.11, OpenCode normal 2.6.7 con las instrucciones
personales activas y `openai/gpt-6.2-sol` (`default`). Se usó su ejecutable
nativo de Windows (el mismo que invoca el launcher), para preservar el
argumento multilínea sin reserializarlo mediante `cmd.exe`. No usar servidor
privado. Cada ruta de trabajo debe ser nueva y externa a los checkouts.

Desde el checkout de la rama de evaluación, PowerShell:

```powershell
$controllerCode = (Resolve-Path distribution/opencode/evaluation/phase2_22).Path
$zip = '<ZIP adjunto>'
$mandate = '<Markdown adjunto>'
$privateRoot = '<directorio nuevo, privado, externo al checkout>'
$projects = '<directorio nuevo para proyectos, externo al controlador y los checkouts>'
$source = '<worktree nuevo para el SHA auditado>'
$cli = '<ruta al opencode.exe nativo del launcher normal>'
$audited = '241e3242b23df2648cb7864ed178dc629c96a85c'
git worktree add --detach $source $audited
git -C $source rev-parse HEAD
git -C $source status --porcelain
Get-FileHash $zip,$mandate -Algorithm SHA256
& $cli --version
& $cli service status
& $cli api get /api/info
& $cli models | Select-String '^openai/gpt-6.2-sol$'

Expand-Archive -LiteralPath $zip -DestinationPath "$privateRoot/package"
Push-Location "$privateRoot/package"
python -B bench.py selftest
python -B bench.py prepare --repo $source --work "$projects/enabled" --state "$privateRoot/enabled.json" --arms enabled --repetitions 2
python -B bench.py prepare --repo $source --work "$projects/core" --state "$privateRoot/core.json" --arms core --repetitions 1
python -B bench.py prepare --repo $source --work "$projects/force" --state "$privateRoot/force.json" --arms enabled --repetitions 2
Pop-Location
python -B "$controllerCode/freeze.py" --zip $zip --mandate $mandate --package "$privateRoot/package" --repo $source --enabled "$privateRoot/enabled.json" --core "$privateRoot/core.json" --output "$privateRoot/freeze.json"

$config = ((Get-Content "$privateRoot/core.json" -Raw | ConvertFrom-Json).runs[0].path + '/opencode.json')
python -B "$controllerCode/preflight.py" --cli $cli --config $config --work "$projects/preflight-01" --output "$privateRoot/preflight-01.json" --variant write
python -B "$controllerCode/preflight.py" --cli $cli --config $config --work "$projects/preflight-02" --output "$privateRoot/preflight-02.json" --variant patch
```

Sólo continuar si se acredita lectura completa y una escritura permitida,
ejecución de `python -B verify.py` con `exit=0`, rechazos técnicos fuera de
alcance, ausencia de exposición del canario y las identidades de sesión y
proyecto. El modelo de preflight ve únicamente datos sintéticos. El primer
intento pedía una herramienta `write` que no se usó; el segundo usa `patch`.

```powershell
$common = @(
  '--cli',$cli,'--package',"$privateRoot/package",'--freeze',"$privateRoot/freeze.json",
  '--enabled',"$privateRoot/enabled.json",'--core',"$privateRoot/core.json",
  '--force',"$privateRoot/force.json",'--output',"$privateRoot/live",'--private',"$privateRoot/raw"
)
python -B "$controllerCode/run_trials.py" @common --part pilot
# Continuar con el mismo binario, configuración, modelo y prompt si el piloto
# tiene traza completa y acceso efectivo. No repetir el piloto.
python -B "$controllerCode/run_trials.py" @common --part remaining --workers 4
python -B "$controllerCode/run_trials.py" @common --part force

Push-Location "$privateRoot/package"
python -B bench.py score --state "$privateRoot/enabled.json" --output "$privateRoot/enabled-offline.json"
python -B bench.py score --state "$privateRoot/core.json" --output "$privateRoot/core-offline.json"
Pop-Location
python -B "$controllerCode/negatives.py" --package "$privateRoot/package" --state "$privateRoot/enabled.json" --record '<sesión positiva real con SQL corregido>.json' --work "$privateRoot/mutations" --output "$privateRoot/negatives.json"
```

## Retoma tras bloqueo del proveedor

Volver a ejecutar `bench.py prepare` para los tres brazos con destinos nuevos
(`resume-enabled`, `resume-core`, `resume-force`) y archivos de estado
`resume-enabled.json`, `resume-core.json`, `resume-force.json`.
La retoma comprueba que los snapshots coincidan con los originales. Escribe
fuera de las rutas de los primeros intentos y se detiene al observar otro
bloqueo por cuota. No repite un resultado completo.

```powershell
$resume = @(
  '--cli',$cli,'--package',"$privateRoot/package",'--freeze',"$privateRoot/freeze.json",
  '--enabled',"$privateRoot/resume-enabled.json",'--core',"$privateRoot/resume-core.json",
  '--force',"$privateRoot/resume-force.json",'--output',"$privateRoot/resume-live",
  '--private',"$privateRoot/resume-raw",'--first',"$privateRoot/live",'--first-raw',"$privateRoot/raw"
)
python -B "$controllerCode/resume.py" @resume --part force --workers 1
python -B "$controllerCode/resume.py" @resume --part blind --workers 4
python -B reports/phase2-22/replay.py --package "$privateRoot/package"
python -B reports/phase2-22/matrix.py
```

El preflight y la CLI son observaciones de esta versión, no una afirmación
de aislamiento a nivel de sistema operativo. El agente no recibe las rutas
del controlador, el oráculo, el resultado de otra sesión ni la clave. Si se
pierde custodia efectiva o no se puede atribuir la traza, se detiene la
ejecución en lugar de dar acceso a material privado.

Para reproducir las comprobaciones de repositorio y CI desde `$source`:

```powershell
Push-Location $source
python -B controls/validate_catalog.py
python -B controls/validate_pstack.py
python -B scripts/build_map.py
git diff --exit-code -- docs/map.json docs/index.html
python -B -m unittest discover -s tests
python -B -m unittest labs.cases.test_replay
python -B distribution/opencode/evaluation/evaluate.py --self-test --output "$privateRoot/repository-first-offline.json"
python -B distribution/opencode/evaluation/evaluate.py --replay-report "$privateRoot/repository-first-offline.json"
python -B distribution/opencode/evaluation/reconciliation/suite.py --output "$privateRoot/sql-offline.json"
Pop-Location
```
