param(
    [ValidateRange(1024, 65535)][int]$Port = 48137
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if ((opencode --version) -ne 'opencode v2.6.7') {
    throw 'Revalidate the profile against the installed OpenCode version first.'
}
if (-not $env:OPENCODE_SERVER_PASSWORD) {
    throw 'Set OPENCODE_SERVER_PASSWORD in this process to a temporary loopback password.'
}
if ((Test-Path (Join-Path $env:ProgramData 'opencode')) -or
    (Get-ItemProperty 'HKLM:\SOFTWARE\Policies\opencode' -Name Config -ErrorAction SilentlyContinue)) {
    throw 'Review machine-managed OpenCode sources before using the isolated profile.'
}

for ($dir = Get-Item $root; $null -ne $dir; $dir = $dir.Parent) {
    foreach ($name in @('opencode.json', 'opencode.jsonc', '.opencode')) {
        if ($dir.FullName -eq $root -and $name -eq 'opencode.json') { continue }
        if (Test-Path -LiteralPath (Join-Path $dir.FullName $name)) {
            throw "Unexpected project or ancestor source: $($dir.FullName)/$name"
        }
    }
}

$state = Join-Path $root ('.local/opencode-phase1/' + [guid]::NewGuid().ToString('N'))
$config = New-Item -ItemType Directory -Path (Join-Path $state 'config/opencode') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'private.json') -Destination (Join-Path $config.FullName 'opencode.json')
$variables = @{
    XDG_CONFIG_HOME = (Join-Path $state 'config')
    OPENCODE_DISABLE_CLAUDE_CODE = '1'
    OPENCODE_DISABLE_CLAUDE_CODE_PROMPT = '1'
    OPENCODE_CONFIG = $null
    OPENCODE_CONFIG_DIR = $null
    OPENCODE_DISABLE_PROJECT_CONFIG = $null
    OPENCODE_CONFIG_PROJECT_DISABLE = $null
    OPENCODE_CONFIG_CONTENT = $null
}
$previous = @{}
foreach ($key in $variables.Keys) {
    $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
    [Environment]::SetEnvironmentVariable($key, $variables[$key], 'Process')
}
Push-Location $root
try {
    opencode serve --hostname 127.0.0.1 --port $Port |
        Where-Object { $_ -notmatch '^server password ' }
    if ($LASTEXITCODE -ne 0) { throw "OpenCode exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
    foreach ($key in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
    }
}
