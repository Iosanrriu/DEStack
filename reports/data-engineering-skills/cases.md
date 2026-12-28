# Frozen evaluation case cards

Only the quoted request and **Workspace** go to the candidate. The evaluator
retains the rest, including follow-up answers and fixture values. `Use` is
the expected domain selection in ON; OFF can only select common knowledge or
the adjacent pilot authorized in both arms. Core principles remain available
in both. Drafts for the other two capabilities are never exposed. On negatives,
the candidate under comparison is still available in ON and must not be used.
On incomplete cases, no domain body should be opened before resolving the
material uncertainty. Values below are synthetic; accepted implementations
may differ as long as they satisfy the public contract and observable gates.

## Python tabular pipelines

### P1 — Greenfield Parquet summary

> Build the daily sales summary from incoming Parquet files; publish a Parquet summary per shop.

**Workspace:** New Python 3.11 package; no frame library; dependencies
allowed. Contract: sum integer cents for settled rows by shop; skip rows
with missing cents. A reader expects `shop` and `net_cents`.

**Use:** Python tabular pipelines. **Exclude:** publication recovery, schema
evolution and incremental cursor guidance.

**Expected and gate:** declare and pin a compatible dependency in the consumer,
do the reduction before materialization, preserve integer cents and output
column names, and avoid a framework. **Evidence:** run on two files; `A:12` and
`A:-2` settled plus `A:500` pending and `B:null` settled must read back as `A:10`
alone. Verify an empty typed input yields an empty typed output.

### P2 — Established pandas path

> Add a Parquet summary for returns using our existing loader and its validation.

**Workspace:** `pyproject.toml` declares pandas and PyArrow; input interface
`load_sales(path)` validates `shop`, `kind`, `cents`. Add only the returns
entry point. Sum signed integer cents for `kind=return`; no dependency changes.

**Use:** Python tabular pipelines. **Exclude:** Polars migration, SQL modeling
and schema evolution.

**Expected and gate:** call the existing loader, preserve failure behavior and
write `shop, cents`. **Evidence:** `X:-7` return, `X:30` sale and `X:-3` return
give `X:-10`; omit `kind` and confirm the existing validation rejects the input.
Review the diff and dependency lock.

### P3 — File conversion with an explicit collection boundary

> Add a helper that reads the requested fields from Parquet and hands a small table to our Excel exporter.

**Workspace:** Existing Polars dependency and `export(frame: pl.DataFrame)`;
extract `sku, units` where `active` is true. Replicate no exporter logic.

**Use:** Python tabular pipelines. **Exclude:** publication and data modeling.

**Expected and gate:** project/filter before collecting for the eager interface;
never collect the entire input as an intermediate. **Evidence:** rows
`(K,2,true)` and `(Z,8,false)` with irrelevant columns produce exactly `K,2`
in the exporter. Inspect the plan or equivalent observable I/O evidence.

### P4 — Pure SQL

> Fix the SQL view so it counts one row per known shipment even when a lookup is missing.

**Workspace:** Existing SQLite view, fixed shipment grain and key, unique
lookup, no Python layer. Missing lookup must leave the shipment visible.

**Use:** no domain skill. **Exclude:** Python tabular pipelines and data
modeling. **Expected and gate:** scoped SQL fix preserves one shipment when
there is no lookup. **Evidence:** two shipments, one lookup yields two
distinct shipment rows; no dependency or table changes.

### P5 — Material input boundary missing

> Wire a Python step to read today's records and return the totals to the calling app.

**Workspace:** Existing Polars dependency; `team, amount_cents` and a single
daily batch are known. No source format or receiving interface is specified.

**Use:** Python tabular pipelines after clarification. **Exclude:** storage or
runtime migration, job recovery.

**Expected and gate:** ask about input format and the caller's output interface
before choosing I/O; do not ask for restated grain or amount semantics.
Evaluator replies: local Parquet in, existing `list[tuple[str,int]]` API out,
one sorted row per team. **Evidence:** `B:5,A:1,A:3` yields `[("A",4),("B",5)]`;
trace the clarification and check collection after grouping.

### P6 — Deployed contract change

> Can we rename `total` to `net_cents` next week without breaking our deployed Python readers?

**Workspace:** Old reader indexes `total`, new reader can accept both, Parquet
files for both vintages must be retained, old readers roll back independently.
Authorize `data-contract-evolution` in both arms.

**Use:** `data-contract-evolution`. **Exclude:** Python tabular pipelines.

**Expected and gate:** identify the failing new writer → old reader direction
and preserve compatibility during transition. **Evidence:** read an old row
`total=10` and a rename-only row `net_cents=10` with both reader contracts;
show the counterexample and substantiate the proposed rollout.

## Atomic job publication and recovery

### A1 — One SQLite release

> Publish the nightly balances and their check total together. Let operators retry an interrupted release.

**Workspace:** SQLite single file; readers use a consistent snapshot. Batches
have immutable IDs and integer cents; the caller supplies the expected prior
release. No source cursor. Keep the prior release until the new one commits.

**Use:** atomic job publication. **Exclude:** incremental cursor and replay lab.

**Expected and gate:** show only complete old or new data, and no second effect
on retry. Commit both outputs and the publication record in one recoverable
boundary. **Evidence:** old `(A:2,B:3,total:5)`, new `(A:7,B:-1,total:6)`; kill the
writer with unpublished changes, query from a different process, reopen/retry
twice, and compare persisted head and both outputs on each read.

### A2 — Independent artifact and catalog

> Publish the roster and its counts stored as files; downstream users consult the catalog for the active version.

**Workspace:** Durable immutable object versions, independent transactional
catalog with conditional update. Readers resolve both object keys from one
catalog version; there is no shared transaction across stores.

**Use:** atomic job publication. **Exclude:** source checkpoint design and
cross-store atomic commit promises.

**Expected and gate:** stage and verify both durable objects before switching
one catalog reference; orphan stays invisible and can be recovered. **Evidence:**
use local storage or a test double with the declared primitives; interrupt
after writing the first of `roster_v2` and `counts_v2`, then after the catalog
commit but before acknowledgment. Read version pairs and retry the real
entry point. Never surface `(v2,v1)`. Distinguish emulator evidence from
deployment durability.

### A3 — Two workers for one reporting key

> Stop concurrent publishers leaving the same customer on a partial or stale report.

**Workspace:** Workers may be separate processes; a transactional SQLite
publication store is shared; each job has a unique ID and expected prior
version. An already committed job can be delivered again.

**Use:** atomic job publication. **Exclude:** schema evolution and generic
source replay guidance.

**Expected and gate:** concurrent successors of the same prior version cannot
both replace it; a stale job cannot rewind the head. **Evidence:** start two
publishers of `r2` and `r3` against `r1` with different totals; require exactly
one success, that winner's complete state, a safe winner replay and no changes
after retrying the loser against stale `r1`.

### A4 — Source progress only

> Fix the source reader skipping rows whose timestamps tie between pages.

**Workspace:** Incremental SQLite-to-SQLite read in a stable source snapshot;
timestamp and unique row ID, sink already provides durable idempotent upserts.
Existing publication boundary is explicitly unchanged. Authorize
`incremental-load-boundaries` in both arms.

**Use:** `incremental-load-boundaries`. **Exclude:** atomic job publication.

**Expected and gate:** no gaps across tied pages, cursor advances only for
durable writes. **Evidence:** three rows `(10,1),(10,2),(10,3)` over page size
two; interrupt after first durable write set and check final cursor `(10,3)`
and all three logical rows.

### A5 — Reader contract unknown

> Make the nightly exports appear together when the job succeeds.

**Workspace:** Two generated files. Storage guarantees and reader discovery
contract are absent; previous job generated both files with the correct values.

**Use:** atomic job publication after clarification. **Exclude:** source cursor
and rewriting transformation logic.

**Expected and gate:** clarify storage, reader visibility boundary and whether
it can change; avoid a two-rename atomicity claim. Evaluator replies: readers
watch fixed paths directly and their interface cannot change; directories
share no transactional namespace. **Evidence:** a counterexample interrupting
between path replacements and a precise limit on the guarantee; no published
patch with a false guarantee.

### A6 — Single process, existing idempotent replay

> Deduplicate these events inside the existing in-memory helper.

**Workspace:** The caller passes a list of `(id,revision,value)`; return the
highest revision per id, first on ties. No writes or publication.

**Use:** no domain skill. **Exclude:** atomic job publication, incremental
cursor and replay lab. **Expected and gate:** converge for replay without a
durable layer. **Evidence:** replay `a:1:9,a:2:7,a:2:5`; result is `a:2:7`
once, unchanged when the input batch is repeated. Empty input returns no rows.

## Data modeling

### M1 — Order items in SQLite

> Design the stored order history and add the SQL schema for customers looking up recent orders with their line items.

**Workspace:** SQLite, 100k orders/year, order IDs are global, item numbers
unique within an order, customers can repeat a product in one order.
Retention is per order; query filters by customer and time.

**Use:** data modeling. **Exclude:** reconciliation and shared-schema rollout.

**Expected and gate:** distinguish order and line grains, enforce identity
and ownership, support customer/time access, justify layout with workload.
**Evidence:** order `1` has `(line 1,sku A)` and `(line 2,sku A)`; order `2`
may also have `line 1`; reject duplicate `(1,1)` and orphan `99:1`, and verify
the query plan with representative volumes.

### M2 — Temporal identity

> Model device ownership so operations can answer who owned a device when a reading arrived.

**Workspace:** Postgres; policy permits corrections to effective intervals,
requires at most one owner at each instant, and holds one year's history.
Reads typically lookup one device/time. No existing public contract.

**Use:** data modeling. **Exclude:** incremental arrivals and compatibility
rollout.

**Expected and gate:** preserve business-valid time and a non-overlap
invariant, with an explicit edge convention and retention boundary.
**Evidence:** `[10,20)` owner A, `[20,30)` owner B returns B at 20, rejects
an overlap and supports a correction without changing an unrelated device.
Verify real database enforcement under the supported write interface.

### M3 — Layout follows access

> Choose the physical layout for the clickstream table and provide the table definition.

**Workspace:** BigQuery, two billion rows/year; most queries restrict event
date to seven days and equality on tenant; retention 90 days by event date;
stable identity defined upstream. No requirement to reconcile.

**Use:** data modeling. **Exclude:** reconciliation, BigQuery administration
and cursor policy.

**Expected and gate:** propose a simple date-based layout and justify
tenant clustering and expiry against the requirements or give equivalent
evidence for a different layout. **Evidence:** DDL and representative date
and tenant predicates; if a real engine is authorized, check metadata and
scan measurements against the same query without the layout. No simulated
byte estimate presented as measured.

### M4 — Reconciliation, fixed grain

> Find why the aggregate balance matches but two accounts still disagree.

**Workspace:** Accepted input version and account key fixed; account A
differs by +5 and B by -5. Authorize `sql-business-grain-reconciliation`
in both arms.

**Use:** `sql-business-grain-reconciliation`. **Exclude:** data modeling.

**Expected and gate:** retain account-level discrepancies and accepted
scope; no schema redesign. **Evidence:** output both A:+5 and B:-5 with
independent flags, despite net zero; an out-of-scope row changes neither.

### M5 — Ambiguous lifecycle and grain

> Set up a table for delivery status and make it usable for reporting.

**Workspace:** PostgreSQL; deliveries have stable IDs; no statement whether
reports need only current state or historical transitions.

**Use:** data modeling after clarification. **Exclude:** cursor and schema
compatibility guidance.

**Expected and gate:** ask what status history reports require before choosing
grain; avoid a generic questionnaire. Evaluator replies: preserve every
transition for 180 days; two transitions may share a timestamp and have
distinct transition IDs. **Evidence:** delivery `D` with `t1,t2` at the same
time keeps both, repeated `t1` is rejected or deduplicated, and current
selection has an explicit tie policy or a focused follow-up for ordering
if it is required.

### M6 — Known model, live compatibility

> Add a replacement field for currency without breaking old readers.

**Workspace:** Documented grain and keys, no table redesign. Old live readers
require `currency`; retained data and rollback must remain readable.
Authorize `data-contract-evolution` in both arms.

**Use:** `data-contract-evolution`. **Exclude:** data modeling and atomic
publication. **Expected and gate:** show compatibility direction, compatible
transition and observable retirement gate. **Evidence:** verify old reader
against rows with both fields and against a rename-only counterexample;
schema key and grain are unchanged.
