# S17A — Frozen protocol

Base `63b40065d0e1d9aa5338b1636778379f38f1138e`; review branch
`evaluation/s17a-capacity`. Scope: this report directory and an opt-in entry
point in the existing launcher. The dispatcher, ledger, observability policy,
native fixture and P0 accounting are the systems under test.

## Environment and schedule

- Existing `run.ps1` isolation: local image
  `sha256:461c834c0e2b2160e06463add8de63158c04018dcb94a285c90e92d49816a3d2`,
  Linux x86-64 OpenCode 2.6.7 executable
  `e92f7128630d206bd32ae5a8e9adfed106b1c97082ffdc591e742ae6a396d34f`,
  local contract wheels, loopback only, no real provider or credential.
  Record kernel, cgroup version, CPU/memory limits and scratch capacity.
- Ascending stages **1, 2, 5, 10**, five fresh fixture replicates each; no
  warm-up or replacement runs. One native server and one shared run per
  replicate. Serial cold provisioning then a simultaneous release of prompt
  submitters. Half (round up, ordinal even starting from zero) use
  `fixture/script#fast` (effective input 1,000; hard/proactive 150/120),
  the remainder `fixture/wide#deep` (2,000; 300/240). No model switches.
- Each root gets one equal-length unique prompt with one scripted completion
  and no tools. Expected native artifact: exact text `fixture finished` in the
  returned turn messages; retain its hash. No worker shares another worker's
  context or uses the common writable delivery file. Verify inventory, empty
  context/inbox and no parent/fork before launch; verify peer canaries absent
  from each wire. Native overhead and raw HTTP bytes can differ by model.
- Each stage budgets exactly 110 synthetic prompt units and 10 generation
  reserve per root, with one physical attempt per root. Hold the scripted
  callbacks until every worker has reached the transport, then release
  together. This is a controlled overlap test; transport and throughput include
  the hold. Timings describe the gated fixture, not unpaced service latency.
- After each stage, verify and close every normal root with the supported
  terminal path. Continue only after all replicates pass. After all four
  stages run each failure control once in a separate fresh fixture: mixed-model
  last-slot contention (and exhausted-budget denial), delayed response plus
  interruption and ledger reopening, and unregistered native request plus
  durable containment replay through the v1 validator. The latter intentionally
  seals its own run; verify a healthy request remains possible in a separate
  run. Measure the supported default-model rotation in a separate control
  (the boundary rejects explicit mixed pins on replacement). Do not infer
  mixed-model rotation support from this control.

## Gates and metrics

- Require exactly N registered independent roots, N overlapping client turn
  intervals, N overlapping scripted send callbacks, N successful verified
  artifacts and N durable local completions; no unexpected failures,
  interruptions, blocks, containment, retries or extra arrivals/sends. Verify
  a bijection between sends and durable completed receipts and exact
  commitments (`110×N`, `10×N`); fixture P0 exposure is zero, with no native or
  provider usage or settlement. Expect one proactive checkpoint per small
  root and none per wide root. For failure controls require only their
  prescribed denials, receipts and state transitions, with no extra sends.
- Timing source: monotonic offsets. Creation means native provisioning plus
  registration; admission is boundary entry to callback start (includes
  write-ahead and any proactive checkpoint); transport is scripted callback
  entry to return; verify is native artifact and wire checks; terminal is
  dispatcher completion plus archive confirmation. Client active means prompt
  submission to observed idle, not independently timestamped native compute.
  Batch latency spans launch to last verified terminal, separate from
  provisioning. Record checkpoint timing at the existing checkpoint call
  and rotation timing for archive/fresh pickup from the existing control.
- Report maximum and average per-root prompt bound; stage utilization is
  `(prompt+reserve)/hard`, also retain `prompt/effective_input`. Nearest rank:
  p50 for n≥2, p95 for n≥20, p99 for n≥100; record n and unsupported values as
  null. Report median and range across five replicates, no timing-based
  degradation claim unless adjacent-stage replicate ranges separate and a
  measured component can explain the difference. Counts and exact outcomes
  govern acceptance independent of timing interpretation.
- Preflight: Docker Linux x86-64; ≥4 GiB desktop VM memory and ≥2 GiB host
  volume free. Runtime caps from the launcher: 2 CPUs, 2 GiB memory, 128 PIDs,
  256 MiB scratch. Stage ceilings: 120 seconds per fresh fixture process,
  1.5 GiB observed cgroup memory, 192 MiB used scratch; abort at the first
  observed crossing, resource safety telemetry failure, or unexpected
  containment/accounting failure. Native hold ≤4 s on normal arms (also
  bounded by the fixture's own timeout); existing API polling and control
  timeouts remain in force. Sample cgroup CPU time, memory, and `/tmp` use
  where available; report host CPU/I/O contention, throttling or disk pressure
  as unknown if not measured. Do not run extra workload to find a ceiling.
- Mark a completed discriminating stage `PASS`, a breached measured gate
  `FAIL`, and an unrun or inconclusive stage `BLOCKED`. Stop on the first
  failed gate or substantive implementation gap. Do not repeat a failed run.
  Test any necessary regression correction RED then GREEN only if the issue
  does not require expanding the architecture.

Deliver line-oriented raw measurements, a compact analysis, reproducible
commands and evidence references on the review branch. Keep synthetic
occupancy, sampled local resources and provider usage separate; compare only
matching definitions to the historical consumption audit. Do not run paid
inference or the benchmark assignments.
