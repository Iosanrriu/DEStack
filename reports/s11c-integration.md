# S11C · Offline benchmark evidence integration

**Provider-dependent readiness: BLOCKED. All 36 candidate assignments are
unstarted.** This integration is ready for operator review once the repository
validation passes.

| Input | Exact commit |
| --- | --- |
| Approved `main` after S13B | `f7f4238dac5b7e9397fdf58d8f9c77e8c05cc038` |
| [S11A preregistration](s11a-benchmark.md) | `a3a274b6f77dba768aec16600a9f5e1654b30c34` |
| [S11B offline readiness](s11b/README.md) | `7e6875787c8f0404fb595faa1cccc7339381642d` |

S11A and S11B are imported unchanged. The integration base above is separate
from S11B's frozen evidence baseline, `f4e02800ab1c2d94a254a50827dfbf9c96a35f2b`.
That pin still governs the reproduction of the [sealed manifest](s11b/manifest.sha256).
The six cases (P5, P4, A3, A6, M2, M4), 18 A/B/C projections, frozen controls,
`openai/gpt-6.2-sol#high` profile and acceptance criteria remain those of the
preregistration and manifest.

The existing [validation workflow](../.github/workflows/validate.yml) retains
the repository and S12 checks and adds the published S11B gate. The gate
regenerates the fixture manifest, runs the readiness tests, and compares
the reciprocal synthetic scoring replay and Investigation output byte-for-byte
against the [criterion ledger](s11b/evidence.json) and
[Investigation record](s11b/investigation.json). It uses the existing S11B
evaluator and P0 components; the replay does not launch OpenCode or contact a
model provider.

Operator review is the stop point. The offline results do not establish
effective provider-side prompt and permission parity, dispatch coverage,
provider bounds, or settled accounting. The [S11A readiness gate](s11a-benchmark.md#readiness-gate-for-a-later-operator)
still governs any separately authorized launch.
