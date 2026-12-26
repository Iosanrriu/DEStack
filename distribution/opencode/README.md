# DEStack with OpenCode

## Repository First (default)

Open the checkout or [consumer root](../README.md) in OpenCode as usual. DEStack's
`opencode.json` registers the local `destack-mode` and denies direct `build`
reads into the two research clones. Project contracts and the local filesystem
are the source of project obligations and principles. Authorized personal
instructions, skills and tools may coexist; a conflicting external source
cannot waive a requirement or its check. Use the canonical local file if an
external skill shadows an ID.

OpenCode combines discovered instructions; it does not resolve contradictions.
Later skill registrations can shadow earlier ones. Config may come from user,
project, ancestor and managed sources. Ordered tool permissions and hard policies
can block tool calls; they do not establish instruction precedence. The
repository's read rules cover the `read` tool for `build`; shell authority,
glob/grep, plugins and other agents are separate surfaces. The effective
configuration can differ from the project file. See the OpenCode V2
[instructions](https://opencode.ai/docs/instructions/),
[skills](https://opencode.ai/docs/skills/) and
[permissions](https://opencode.ai/docs/permissions/).

From DEStack, with an installed OpenCode CLI and its usual provider access:

```powershell
python -B distribution/opencode/evaluation/evaluate.py
```

See [the acceptance contract](../../docs/evaluation.md#repository-first-t8t9)
for repetitions, offline controls and report interpretation.

## Optional Phase 1 diagnostic and benchmark

Windows, OpenCode `2.6.7`. The private launch stages `private.json` in a fresh
user config directory, disables Claude inheritance, and refuses
machine/ancestor OpenCode configuration. It binds to loopback and uses the
installed provider login, without changing the shared service or global config.

Start the server in one PowerShell terminal. Use a temporary connection
password known only to the two local shells. Type it at the prompt.

```powershell
$key = Read-Host 'Temporary local server password' -AsSecureString
$env:OPENCODE_SERVER_PASSWORD = [Net.NetworkCredential]::new('', $key).Password
.\distribution\opencode\serve.ps1
```

In the second terminal, run the four short model sessions and the negative
API activation probes. These model calls consume the existing OpenAI plan.
If the model or provider is unavailable, retain the failure and do not
substitute a model for T2. Stop the private server with Ctrl+C when done.

```powershell
$key = Read-Host 'Same local server password' -AsSecureString
$env:OPENCODE_PASSWORD = [Net.NetworkCredential]::new('', $key).Password
.\distribution\opencode\verify.ps1
Remove-Item Env:OPENCODE_PASSWORD
```

The scripts use port `48137`; pass `-Port` to both to change it. Each run
uses new sessions and saves sanitized evidence under `.local/opencode-audits/`. The audit
records only model-facing skill IDs, instruction source labels, call
identities and metrics; no raw system prompt, credentials or output text.
T4 compares advertised vs explicitly loadable. T5 verifies path resolution,
MCP/reference absence and four rejected activations. T6 checks the existing
synthetic fixture, with original principles loaded and the command returning
zero. Success of T4/T6 does not establish implicit skill-selection quality.

T0 was run in an empty directory outside DEStack, with the existing shared
service (`build`, same model, exact T1 prompt). Use the known T1 session and
that T0 session to re-extract sanitized metadata without new inference:

```powershell
.\distribution\opencode\audit.ps1 -Case T0 -Session ses_d570164d9ffeSEXl43tq0Q4oJ7
.\distribution\opencode\audit.ps1 -Case T1 -Session ses_d570cb1a7ffdeZzbzlDumKln2h
opencode session list --max-count 10 --format table
opencode stats --project . --days 0 --json
```

These are the historical Phase 1 probes. Current repository instructions have
changed; the prescribed old prompts and private profile remain available for
diagnosis, not to replace that baseline. OpenCode's experimental context index estimates are partly reconstructed.
Re-querying a past session can change category estimates. Preserve the
original T1 numbers in the [evaluation report](../../reports/phase1.md);
never replace them with a fresh prompt. Project statistics aggregate runs
and cannot isolate T2 cost.
