# Reference-class estimation — v0.1

Use the [sanitized activity catalogue](measurements.json) and
[Issue #16](https://github.com/Iosanrriu/DEStack/issues/16) before execution.
Record the approved contract, what is already reusable, and remaining
investigation, implementation, deterministic verification, integration,
remediation, publication and review. Record time and prompt exposure
separately; avoid counting nested duration, repeated phase totals or shared
verification twice.

| Similarity dimension | Points |
| --- | ---: |
| Functional contract and output | 30 |
| Technology, runtime and data shape | 20 |
| Verification, oracle and failure controls | 20 |
| Scope and complexity | 15 |
| Dependencies and coordination | 15 |

Multiply each weight by 1 for a match, 0.5 for partial or 0 for mismatch or
unknown. At least 80 points permits a first pass. A critical runtime,
correctness, security or dependency mismatch must be estimated separately.
For example, S22B's archive-only work against the prior Loyalty archive scores
85 (30+20+20+7.5+7.5); public PR CI and expanded evidence scope still differ.
Running native S17A to predict live account limits is ineligible regardless
of any superficial similarity.

Freeze one record per package and an aggregate: timestamp, forecast ID and
version, references, scores, provider/model/verified variant, environment,
scope and finish criteria, point/range for session and calendar minutes,
prompt/output counts, dependencies, reserve and deadline. Report calendar
critical path and processed-token envelope independently. A provisional 3×
factor may be applied once to an unbuffered comparable allowance; it is not a
point forecast. About 20M prompt tokens is descriptive history, not an
admission gate or an account allowance.

Keep actuals separate from the original forecast. For an eligible positive
forecast `F` and comparable actual `A`, signed error is `(A−F)/F`, absolute
error `|A−F|`, relative error `|A−F|/F`, and a near-hit is relative error
≤20%. Report low/high interval coverage (inclusive) and deadline misses
separately. Group by metric, methodology and comparable profile; report
eligible denominators, signed median bias, median absolute relative error,
coverage, interval widths, accepted deliverables and reason counts for
blocked, censored, invalid, missing or changed-scope outcomes. Exclude partial
samples and invalid clocks only from numerical scoring, never from the ledger.
A metered token result can remain eligible even when timing is invalid.

The [frozen S22B case](forecast.json) is one prospective sample. Report its
actuals and any adjustment in the PR handoff with the same boundaries.
S19C's blocked pilot, S20B.5's censored executions, and S20B.4R's invalid
end-to-end wall clock stay in the reference cohort with their limitations.
No parameter adjustment or accuracy trend is supported by one observation.
