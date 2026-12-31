param(
    [Parameter(Mandatory = $true)][string]$Binary,
    [Parameter(Mandatory = $true)][string]$Wheelhouse,
    [Parameter(Mandatory = $true)][ValidateSet('baseline', 'corrected')][string]$Phase,
    [Parameter(Mandatory = $true)][string]$Configuration,
    [Parameter(Mandatory = $true)][string]$Evidence
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$runtime = (Resolve-Path $Binary).Path
$wheels = (Resolve-Path $Wheelhouse).Path
$inputFile = (Resolve-Path $Configuration).Path
$output = (Resolve-Path $Evidence).Path
if ($output -eq $repo -or $output.StartsWith($repo + [IO.Path]::DirectorySeparatorChar, 'OrdinalIgnoreCase')) {
    throw 'Capture into a new evidence directory outside the worktree.'
}
$marker = [IO.File]::Open((Join-Path $output "$Phase.started"), 'CreateNew', 'Write')
$marker.Dispose()

# Reuse the pinned runtime and isolation profile of native_containment/run.ps1.
$image = 'sha256:461c834c0e2b2160e06463add8de63158c04018dcb94a285c90e92d49816a3d2'
$stage = Join-Path (Split-Path $runtime) "destack-s12b-stage-$([guid]::NewGuid().ToString('N'))"
$isolation = @(
    'run', '--rm', '--pull', 'never', '--network', 'none', '--read-only',
    '--cap-drop', 'ALL', '--cap-add', 'SETUID', '--cap-add', 'SETGID',
    '--cap-add', 'CHOWN', '--cap-add', 'DAC_OVERRIDE', '--cap-add', 'KILL',
    '--security-opt', 'no-new-privileges', '--pids-limit', '128', '--memory', '2g', '--cpus', '2',
    '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m,mode=1777', '--env', 'PYTHONDONTWRITEBYTECODE=1'
)
$files = @(
    'controls/context_governance.py',
    'controls/execution_observability.py',
    'catalog/core/skills/execution-observability/detectors.py',
    'distribution/opencode/evaluation/p0/accounting.py',
    'distribution/opencode/native_containment/boundary.py',
    'distribution/opencode/native_containment/probe.py',
    'contracts/execution-event/requirements.txt',
    'contracts/execution-event/validate.py',
    'contracts/execution-event/schema.v1.json',
    'reports/s12b/capture.py',
    'reports/s12b/delivery-contract.txt'
)
try {
    foreach ($file in $files) {
        $destination = Join-Path $stage $file
        [void](New-Item -ItemType Directory -Force (Split-Path $destination))
        Copy-Item -LiteralPath (Join-Path $repo $file) -Destination $destination
    }
    Copy-Item -LiteralPath $inputFile -Destination (Join-Path $stage 'fixture.json')
    $install = $isolation + @(
        '--mount', "type=bind,source=$stage,target=/src",
        '--mount', "type=bind,source=$wheels,target=/wheels,readonly", $image,
        'python', '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check', 'install',
        '--no-index', '--no-cache-dir', '--only-binary=:all:', '--root-user-action=ignore',
        '--find-links=/wheels', '--target', '/src/contract-deps',
        '-r', '/src/contracts/execution-event/requirements.txt'
    )
    & docker @install
    if ($LASTEXITCODE -ne 0) { throw 'Offline wheel install failed before native launch.' }
    $launch = $isolation + @(
        '--mount', "type=bind,source=$stage,target=/src,readonly",
        '--mount', "type=bind,source=$runtime,target=/opt/opencode,readonly",
        '--env', 'PYTHONPATH=/src:/src/contract-deps', $image,
        'python', '-B', '/src/reports/s12b/capture.py', $Phase, '/src/fixture.json'
    )
    $capture = & docker @launch
    if ($LASTEXITCODE -ne 0) { throw "Capture failed in $Phase; do not relaunch this arm." }
    $capture | Set-Content -LiteralPath (Join-Path $output "$Phase.json") -Encoding ascii
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse }
}
