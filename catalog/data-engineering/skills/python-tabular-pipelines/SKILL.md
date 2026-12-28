---
name: python-tabular-pipelines
description: Build or simplify Python pipelines that read, transform and write tabular data. Use for frame interfaces, Parquet I/O and materialization decisions. Skip SQL-only work, routine I/O without a pipeline decision and compatibility rollouts across deployed readers.
---

# Python tabular pipelines

1. Read the consumer's dependency manifest, contracts, call sites and
   validation. Reuse existing readers, writers and transformations where their
   grain, types and failure behavior match. Extract a function for a cohesive
   transformation or shared rule; inline pass-through layers. Keep changes
   local until a real second use requires sharing.
2. Use the declared engine, supported versions and I/O interfaces. For a
   compatible greenfield pipeline, propose Polars and record the choice and
   dependency in the consumer's existing contract and manifest. Check platform,
   interoperability, data size and deployability; choose another engine when
   these constraints warrant it. Do not add an engine just for a second API
   that the current one already supplies.
3. Define input and output grain, names, types, null/key policy and any order
   required at the boundary. Check external data there using the repository's
   existing schema mechanism or native engine facilities. Keep transformations
   separate from I/O and use native expressions rather than Python row loops
   when they implement the same semantics. Ask only for a missing fact that
   changes the behavior or public interface.
4. With Polars, use `scan_parquet` for deferred reads when projection, filtering
   or aggregation should run before materialization. Use `read_parquet` when a
   bounded eager frame is already the contract. Use `sink_parquet` for deferred
   writes when the plan and deployment support it; `collect` only where an eager
   interface or bounded operation requires a frame, then `write_parquet` if that
   frame is the result. Check actual engine support and memory demands; a lazy
   plan is no guarantee of streaming. Keep file/dataset layout and overwrite
   behavior in the consumer contract.
5. Read back the actual output and compare rows and types with representative
   input, including empty and invalid cases as applicable. Check that the
   chosen execution boundary and existing callers still work. Use existing
   lint for structural rules; verify data behavior separately.

[Minimal Polars example](references/summary.py) specifies a lazy transform and
materializes directly into a Parquet sink.
