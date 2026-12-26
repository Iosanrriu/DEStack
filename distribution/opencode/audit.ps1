param(
    [ValidateSet('T0', 'T1', 'T2', 'T3', 'T4', 'T5', 'T6')][string]$Case,
    [Parameter(Mandatory)][string]$Session,
    [int]$Port = 48137,
    [string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (!$OutputDirectory) {
    $OutputDirectory = Join-Path $root ('.local/opencode-audits/' + [guid]::NewGuid().ToString('N'))
}
$connection = @()
if ($Case -notin @('T0', 'T1')) { $connection = @('--server', "http://127.0.0.1:$Port") }
function Get-Api($Endpoint) {
    $data = opencode api get $Endpoint @connection | Out-String
    if ($LASTEXITCODE -ne 0) { throw "OpenCode request failed: $Endpoint" }
    $data | ConvertFrom-Json
}

$version = (Get-Api '/api/info').version
$sessionInfo = (Get-Api "/api/session/$Session").data
$usage = (Get-Api "/api/experimental/session/$Session/context/usage").data
$raw = (Get-Api "/api/experimental/session/$Session/context/raw?includePrompt=true").data
$messages = (Get-Api "/api/session/$Session/message?limit=100").data
if ($usage.sessionID -ne $Session -or !$sessionInfo) { throw 'Session evidence is unavailable.' }
$guidance = ($raw.parts | Where-Object { $_.slot -eq 'system' -and $_.title -eq 'skill-guidance' }).text
$advertised = @([regex]::Matches([string]$guidance, '<id>([a-zA-Z0-9._:/-]+)</id>') |
    ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)
$report = [ordered]@{
    case = $Case
    date = (Get-Date -Format 'yyyy-MM-dd')
    harness = "OpenCode $version"
    session = $Session
    agent = $sessionInfo.agent
    workspace = if ($Case -eq 'T0') { 'empty directory outside DEStack' } else { 'DEStack' }
    model = $sessionInfo.model
    announcedSkills = $advertised
    usage = [ordered]@{
        estimatedTotal = $usage.estimatedTotal
        window = $usage.window
        compactionCount = $usage.compactionCount
        buckets = @($usage.buckets | Select-Object id,tokens)
        steps = @($usage.steps | Select-Object prompt,input,output,reasoning,cacheRead,cacheWrite)
        sources = @($raw.parts | Where-Object { $_.category -in @('agents_global','agents_local','mcp','skills') -and $_.slot -eq 'system' } |
            Select-Object category,@{n='source';e={ (($_.title -replace [regex]::Escape($root),'.') -replace [regex]::Escape($HOME),'~') }},tokens)
    }
    manualActivations = @()
    tools = @()
    ready = $false
    simpleAnswer = $false
}
foreach ($msg in $messages) {
    if ($msg.type -eq 'skill') {
        $report.manualActivations += $msg | Select-Object skillID,name
    }
    if ($msg.type -ne 'assistant') { continue }
    foreach ($part in $msg.content) {
        if ($part.type -eq 'tool') {
            $replay = $part.state.input.command -eq 'python -m unittest labs.cases.test_replay'
            $report.tools += [ordered]@{
                name = $part.name
                state = $part.state.status
                skill = $(if ($part.name -eq 'skill') { $part.state.input.id })
                path = $(if ($part.name -eq 'read') {
                    $part.state.input.path -replace [regex]::Escape($root),'.' -replace [regex]::Escape($HOME),'~'
                })
                replayCheck = $replay
                exit = $(if ($replay) { $part.state.metadata.exit })
            }
        }
        if ($part.type -eq 'text' -and $part.text.Trim() -ceq 'READY') { $report.ready = $true }
        if ($part.type -eq 'text' -and $part.text.Trim() -ceq '4') { $report.simpleAnswer = $true }
    }
}
$output = Join-Path $OutputDirectory "$Case-context-audit.json"
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$file = [IO.File]::Open($output, [IO.FileMode]::CreateNew)
try {
    $writer = [IO.StreamWriter]::new($file)
    try { $writer.WriteLine(($report | ConvertTo-Json -Depth 12)) }
    finally { $writer.Dispose() }
} finally {
    $file.Dispose()
}
Write-Output $output
