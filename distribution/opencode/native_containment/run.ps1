param(
    [Parameter(Mandatory = $true)][string]$Binary,
    [switch]$Red,
    [string[]]$Test,
    [string]$Wheelhouse,
    [switch]$S17A
)
$ErrorActionPreference = 'Stop'
if ($S17A -and ($Red -or $Test -or -not $Wheelhouse)) {
    throw 'S17A requires the local contract wheelhouse and runs its frozen schedule.'
}
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$runtime = (Resolve-Path $Binary).Path
$image = 'sha256:461c834c0e2b2160e06463add8de63158c04018dcb94a285c90e92d49816a3d2'
$stage = Join-Path (Split-Path $runtime) "destack-fixture-$([guid]::NewGuid().ToString('N'))"
$files = @(
    'controls/context_governance.py',
    'controls/execution_observability.py',
    'catalog/core/skills/execution-observability/detectors.py',
    'distribution/opencode/evaluation/p0/accounting.py',
    'distribution/opencode/native_containment/boundary.py',
    'distribution/opencode/native_containment/probe.py',
    'contracts/execution-event/requirements.txt',
    'contracts/execution-event/validate.py',
    'contracts/execution-event/schema.v1.json'
)
$isolation = @(
    'run', '--rm', '--pull', 'never', '--network', 'none', '--read-only',
    '--cap-drop', 'ALL', '--cap-add', 'SETUID', '--cap-add', 'SETGID', '--cap-add', 'CHOWN',
    '--cap-add', 'DAC_OVERRIDE', '--cap-add', 'KILL', '--security-opt', 'no-new-privileges',
    '--pids-limit', '128', '--memory', '2g', '--cpus', '2',
    '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m,mode=1777',
    '--env', 'PYTHONDONTWRITEBYTECODE=1'
)
$pythonPath = '/src'
if ($Wheelhouse) { $pythonPath += ':/src/contract-deps' }
$entry = 'distribution/opencode/native_containment/probe.py'
if ($S17A) {
    $entry = 'reports/s17a-capacity/measure.py'
    $files += $entry
}
$arguments = $isolation + @(
    '--mount', "type=bind,source=$runtime,target=/opt/opencode,readonly",
    '--mount', "type=bind,source=$stage,target=/src,readonly",
    '--env', "PYTHONPATH=$pythonPath", $image,
    'python', '-B', "/src/$entry"
)
if (-not $S17A) { $arguments += '-v' }
if ($Red) { $arguments += '--red' }
if ($Test) { $arguments += $Test }
try {
    foreach ($file in $files) {
        $destination = Join-Path $stage $file
        [void](New-Item -ItemType Directory -Force (Split-Path $destination))
        Copy-Item (Join-Path $repo $file) $destination
    }
    if ($Wheelhouse) {
        $Wheelhouse = (Resolve-Path $Wheelhouse).Path
        # rpds needs a loadable shared object. Keep /tmp noexec and stage the
        # Linux dependencies before mounting the fixture sources read-only.
        $install = $isolation + @(
            '--mount', "type=bind,source=$stage,target=/src",
            '--mount', "type=bind,source=$Wheelhouse,target=/wheels,readonly", $image,
            'python', '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check', 'install',
            '--no-index', '--no-cache-dir', '--only-binary=:all:', '--root-user-action=ignore',
            '--find-links=/wheels', '--target', '/src/contract-deps',
            '-r', '/src/contracts/execution-event/requirements.txt'
        )
        & docker @install
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    & docker @arguments
    exit $LASTEXITCODE
} finally {
    if (Test-Path $stage) { Remove-Item -LiteralPath $stage -Recurse }
}
