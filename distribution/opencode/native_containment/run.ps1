param(
    [Parameter(Mandatory = $true)][string]$Binary,
    [switch]$Red
)
$ErrorActionPreference = 'Stop'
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
    'distribution/opencode/native_containment/probe.py'
)
$arguments = @(
    'run', '--rm', '--pull', 'never', '--network', 'none', '--read-only',
    '--cap-drop', 'ALL', '--cap-add', 'SETUID', '--cap-add', 'SETGID', '--cap-add', 'CHOWN',
    '--cap-add', 'DAC_OVERRIDE', '--cap-add', 'KILL', '--security-opt', 'no-new-privileges',
    '--pids-limit', '128', '--memory', '2g', '--cpus', '2',
    '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m,mode=1777',
    '--mount', "type=bind,source=$runtime,target=/opt/opencode,readonly",
    '--mount', "type=bind,source=$stage,target=/src,readonly",
    '--env', 'PYTHONPATH=/src', '--env', 'PYTHONDONTWRITEBYTECODE=1', $image,
    'python', '-B', '/src/distribution/opencode/native_containment/probe.py', '-v'
)
if ($Red) { $arguments += '--red' }
try {
    foreach ($file in $files) {
        $destination = Join-Path $stage $file
        [void](New-Item -ItemType Directory -Force (Split-Path $destination))
        Copy-Item (Join-Path $repo $file) $destination
    }
    & docker @arguments
    exit $LASTEXITCODE
} finally {
    if (Test-Path $stage) { Remove-Item -LiteralPath $stage -Recurse }
}
