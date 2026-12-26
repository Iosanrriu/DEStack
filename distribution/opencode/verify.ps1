param([int]$Port = 48137)

$ErrorActionPreference = 'Stop'
if (!$env:OPENCODE_PASSWORD) { throw 'Set OPENCODE_PASSWORD to the temporary server password.' }
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$output = New-Item -ItemType Directory -Path (Join-Path $root ('.local/opencode-audits/' + [guid]::NewGuid().ToString('N'))) -Force
$server = "http://127.0.0.1:$Port"
$model = 'openai/gpt-6.2-sol#high'

function Invoke-TestApi($method, $endpoint, $body, [switch]$ExpectDenial) {
    $arguments = @('api', $method, $endpoint, '--server', $server)
    if ($null -ne $body) {
        $json = $body | ConvertTo-Json -Depth 4 -Compress
        if (!$PSNativeCommandArgumentPassing -or $PSNativeCommandArgumentPassing -eq 'Legacy') {
            $json = $json.Replace('"', '\"')
        }
        $arguments += @('--data', $json)
    }
    $ErrorActionPreference = 'Continue'
    $result = opencode @arguments 2>&1 | Out-String
    if ($ExpectDenial) {
        if ($LASTEXITCODE -eq 0) { return 204 }
        if ($result -match 'HTTP (403|404)') { return [int]$Matches[1] }
        throw "Unexpected activation response for $endpoint"
    }
    if ($LASTEXITCODE -ne 0) {
        $status = if ($result -match 'HTTP (\d{3})') { $Matches[1] } else { 'unknown' }
        throw "OpenCode request failed: $endpoint (HTTP $status)"
    }
    $result | ConvertFrom-Json
}

function Invoke-Test($case, $prompt) {
    $events = opencode run --server $server --agent build --model $model `
        --title "DEStack Phase 1 $case" --format json $prompt |
        ForEach-Object { $_ | ConvertFrom-Json }
    if ($LASTEXITCODE -ne 0 -or !$events -or ($events.type -contains 'error')) {
        throw "OpenCode $case did not complete"
    }
    $id = @($events | Select-Object -ExpandProperty sessionID -Unique)
    if ($id.Count -ne 1) { throw "Expected one new session in $case" }
    $path = & (Join-Path $PSScriptRoot 'audit.ps1') -Case $case -Session $id[0] -Port $Port -OutputDirectory $output.FullName
    Write-Host $path
    Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
}

Push-Location $root
try {
    $t2 = Invoke-Test 'T2' ('Responde {0}nicamente READY. No consultes archivos, no utilices herramientas y no actives skills.' -f [char]0x00FA)
    $t3 = Invoke-Test 'T3' 'Cuanto es 2 + 2? Responde solo con el numero.'
    foreach ($trial in @($t2, $t3)) {
        if (@($trial.announcedSkills).Count -ne 1 -or $trial.announcedSkills[0] -ne 'destack-mode' -or
            $trial.tools.Count -or $trial.manualActivations.Count -or
            @($trial.usage.sources | Where-Object source -notin @('.\AGENTS.md', './AGENTS.md', 'skill-guidance')).Count) {
            throw "$($trial.case): unexpected context source or activation"
        }
    }
    if (!$t2.ready -or !$t2.usage.window.measured -or !$t2.usage.window.limit -or
        $t2.usage.window.measured / $t2.usage.window.limit -gt 0.15 -or !$t3.simpleAnswer) {
        throw 'T2 or T3 did not meet the acceptance contract'
    }
    $location = Invoke-TestApi 'get' '/api/location'
    if ($location.directory -ne $root) { throw 'Wrong OpenCode location' }
    $skills = (Invoke-TestApi 'get' '/api/skill').data
    $expectedPaths = @{
        'destack-mode' = 'catalog/core/skills/destack-mode/SKILL.md'
        'principle-prove-it-works' = 'references/pstack/skills/principle-prove-it-works/SKILL.md'
        'principle-make-operations-idempotent' = 'references/pstack/skills/principle-make-operations-idempotent/SKILL.md'
    }
    if (@($skills).Count -ne $expectedPaths.Count) { throw 'Unexpected exposed skill inventory' }
    foreach ($skill in $skills) {
        if (!$expectedPaths.ContainsKey($skill.id) -or
            (Resolve-Path -LiteralPath (Join-Path $root $expectedPaths[$skill.id])).Path -ne $skill.path) {
            throw "Unexpected source for skill $($skill.id)"
        }
    }
    foreach ($endpoint in @('reference', 'mcp')) {
        if (@((Invoke-TestApi 'get' "/api/$endpoint").data).Count) {
            throw "Unexpected $endpoint source"
        }
    }
    $t4 = Invoke-Test 'T4' 'Carga explicitamente principle-prove-it-works con la herramienta skill. Di en una frase como sabrias que un cambio funciona. No leas otros archivos.'
    if ($t4.tools.Count -ne 1 -or $t4.tools[0].skill -ne 'principle-prove-it-works' -or
        $t4.tools[0].state -ne 'completed' -or $t4.announcedSkills -contains 'principle-prove-it-works') {
        throw 'T4: expected the hidden principle to load explicitly without additional tools'
    }
    $t6 = Invoke-Test 'T6' 'En el laboratorio sintetico existente, verifica la idempotencia y que se conserva el primer evento. Carga primero principle-make-operations-idempotent y principle-prove-it-works con skill. Luego ejecuta exactamente python -m unittest labs.cases.test_replay. No edites archivos ni ejecutes otros comandos.'
    $loaded = @($t6.tools | Where-Object { $_.name -eq 'skill' -and $_.state -eq 'completed' } | ForEach-Object skill)
    if ('principle-make-operations-idempotent' -notin $loaded -or 'principle-prove-it-works' -notin $loaded -or
        !($t6.tools | Where-Object { $_.replayCheck -and $_.state -eq 'completed' -and $_.exit -eq 0 })) {
        throw 'T6: required principle loads or independent replay check missing'
    }

    $payload = @{
        title = 'DEStack-Phase-1-T5'
        agent = 'build'
    }
    $probe = (Invoke-TestApi 'post' '/api/session' $payload).data
    if (!$probe.id -or $probe.location.directory -ne $root) { throw 'Wrong T5 probe location' }
    $session = $probe.id
    $denials = foreach ($id in @('opencode', 'agents-sdk', 'data-replay-lab', 'principle-fix-root-causes')) {
        $status = Invoke-TestApi 'post' "/api/experimental/session/$session/skill" @{id = $id; resume = $false} -ExpectDenial
        [ordered]@{id = $id; status = $status}
    }
    [ordered]@{
        session = $session
        exposed = $expectedPaths
        references = 0
        mcp = 0
        explicitActivation = @($denials)
    } | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $output.FullName 'T5-isolation.json') -Encoding UTF8
    if ($denials | Where-Object { $_.status -notin @(403, 404) }) { throw 'T5: unexpected activation outcome' }
    Write-Host 'T2-T6 checks passed'
} finally {
    Pop-Location
}
