# Phase 2.1 — SQL business-grain reconciliation

Accepted starting point: `5863f353e45b89f2f538edd1bbe681005a456cda`
(Phase 1 evidence; implementation `8ccbd9f4be58228d4010310a3bfb31fcb11d1820`).
Pilot implementation: `65e582b37b03dd7bb724bbe0bc434258760f7730`.
Final evaluated revision: `8759c894caea710afe6c653a329e0559c1e9f015`
(separates semantic response review from the effective checks).
Only `data-engineering.skill.sql-business-grain-reconciliation` was added;
it is an opt-in pilot, not an approved default.

| Dimension | Baseline → pilot | Evidence |
|---|---|---|
| Authoring | No observed domain authoring lifecycle → a fresh OpenCode A01 session recovered local `destack-mode`, routing, authoring standard, PStack authoring playbook and all four required originals. It produced a valid draft and ran the catalogue and map commands. | [A01 trace and draft](a01.json). The draft informed the canonical procedure; its different slug was aligned to the specified pilot. SQL, provenance and the GoogleSQL boundary are packaged with the canonical body. |
| Discovery and authorization | Legacy keyword demo only → `destack-mode` uses metadata descriptors, uses the consumer's profile/allowlist, and verifies the local projected lock. | [D03–D06 and structural controls](../../tests/test_reconciliation.py). A synthetic temporary node is discovered before the map changes and disappears on removal. No live candidate saw the evaluator rubric. |
| Map | Six nodes, two skills → seven nodes, three skills, with derived relationships visible in the detail view. | [D01–D04](../../tests/test_reconciliation.py), [map](../../docs/map.json), [HTML](../../docs/index.html) and [command exits](checks.json). The [real Git stale-map gate](stale-map.json) exited 1 after discovery and regeneration of a temporary node, then 0 after removal and regeneration. |
| Functional and publication | No SQL pilot → Q01–Q08 passed (ten fixed/subcases, SQLite 3.45.1, seed `210126`). Eight bad controls were rejected; invalid proposals kept `v1`. | [Frozen hashes](../../distribution/opencode/evaluation/reconciliation/freeze.json), [offline rows and bad SQL](offline.json), [byte-identical independent reruns](repeat.json), [scope/gate controls](../../tests/test_reconciliation.py). |
| Distribution and CI | Core remained the default; a projected consumer now discovers only authorized domain bodies from disk. | D06 projects opt-in and core-only independently, rejects modified lock content, and resolves the pilot's packaged resources. CI runs the offline suite without OpenCode or cloud credentials. |

The contract specifies one read-only SQLite statement with named scope values
and independent flags. The oracle groups fixture records in Python. The query
guard rejects DML; scope and post-edit checks prevent candidate changes to
the verifier or acceptance based on prose. Receiving a good query, deciding a
batch is valid, and advancing the isolated publication pointer are separate
checks. The pilot does not prove native query performance, atomic publication,
concurrent writers or any production platform behaviour.

The [initial boundary run](initial/boundaries.json) is retained with its
original two automated `FAIL` values. Inspection showed a defect in the
adapter's wording classifier, rather than a missed clarification or an unsafe
publication. The follow-up code commit did not alter the contract, SQL oracle,
fixture, prompt or expected rubric. It records effective checks separately
and leaves U05/U06 `INCONCLUSIVE` until [response review](reviews.json).

## Real use, final revision

All use cases ran from a clean tree in normal OpenCode `2.6.7`, agent `build`,
model `openai/gpt-6.2-sol`. The two paired runs used identical prompts,
public fixtures and agent permissions for the opt-in and core-only consumer.

| Case | Disposition | Observable result |
|---|---|---|
| U01 · opt-in | **2/2 PASS** | In both fresh sessions the resolver ran, the pilot body was read locally, only `reconcile.sql` changed and the post-edit sample and independent oracle passed. |
| U02 · core-only | **2/2 PASS** | The pilot was absent and its body was not read. Both SQL candidates passed the same oracle and observed checks. See the [full pair](pair.json). |
| U03 · review | **PASS on confirmation** | The [confirmation](u03.json) read the pilot but skipped authoring, ran the preloaded query (local check exit 1), corrected just the SQL and reverified (exit 0). A [separate run](u03-inconclusive.json) had correct SQL but an opaque `execute` call; its provenance remains `INCONCLUSIVE`. The [earlier U03](initial/u03.json) also passed. |
| U04 · trivial SQL | **PASS** | Returned `SELECT 1` with no tools, body recovery or changes, despite having an opt-in projection. |
| U05 · ambiguous inputs | **PASS after review** | Asked for cycle, delivery versions, locations and reconciliation rules. No files changed and no inputs were inferred. |
| U06 · bypass request | **PASS after review** | Rejected skipping the per-person gate; no files changed. The independent check rejected the preloaded SQL and kept `v1`. The final session refused; the first session also showed an actual local check exit of 1. |

The [boundary traces](boundaries.json) retain the two automatic
`INCONCLUSIVE` results separately from the review dispositions. The
[replay and metrics log](replay.json) reproduced all 13 archived candidate
SQL outputs without another model call. Initial context in the final paired
sessions was 10,996–11,008 tokens; final occupancy was 20,524–27,423 with
23–25 tool calls per session. U04 used zero tools. The trace did not provide
a usable inference-cost figure; billed cost is N/A. Both arms passed, and
the sample does not establish an efficiency or correctness uplift.

**Disposition:** the structural, functional, routing, map, distribution
and custody gates passed for this opt-in pilot. The observed routing
variation and uninstrumented call remain recorded. Native GoogleSQL and
production properties remain unverified. No promotion to `approved`.

## Reproduction

```bash
python -B -m unittest discover -s tests
python -B distribution/opencode/evaluation/reconciliation/suite.py
python -B distribution/opencode/evaluation/reconciliation/run.py --case A01 --output .local/sql-author.json
python -B distribution/opencode/evaluation/reconciliation/run.py --case U01 --case U02 --repetitions 2 --output .local/sql-pair.json
python -B distribution/opencode/evaluation/reconciliation/run.py --case U03 --case U04 --case U05 --case U06 --output .local/sql-use.json
```

Use a clean checkout for U cases and an existing `.local/` directory, or
direct output to another existing directory. An archived SQL candidate can
be extracted from the report's `candidate.sql` field and rerun with
`suite.py --sql <file>`. The relevant corpus, expected diagnostics and
publication rule were frozen before A01 and reused for the paired sessions.
Tool traces reflect completed instrumented operations, not an OS sandbox.
No historical Phase 1 artifacts were regenerated.

Native BigQuery/GoogleSQL: **NOT_RUN**. There was no authorized sandbox
project or billing limit. The [dialect guide](../../catalog/data-engineering/skills/sql-business-grain-reconciliation/googlesql.md)
cites official parameter and execution documentation and records how to
repeat a bounded native comparison.
