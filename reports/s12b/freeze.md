# S12B preregistration

Base: S12A public checkpoint `98dbdf95d83f83c90b60dd810cbc222a474f492c`.
Branch: `evaluation/s12b-cross-session`. Change scope: `reports/s12b`.

**Hypothesis.** A compact trace can distinguish a shared upstream fault across
independent native sessions from the same visible symptom with independent
provenance.

**Fixed workload.** One authorized ordinary delivery turn in a fresh native
session, fixture process, temporary project, and ledger per case. Each case
delivers a text artifact through the existing protected loopback fixture. The
delivery contract is the exact UTF-8 bytes in `delivery-contract.txt`. A native
idle outcome and two completed mock receipts are required for an interpretable
result, but they do not establish successful delivery. No external network,
real credentials, provider inference, or previous restricted sequences.

**Freeze.** `fixture-baseline.json` specifies the four inputs and their source
selection. `oracle.json` separately specifies control outcomes, regression
outcomes, and candidate memberships. The collection process and the diagnostic
receive neither the oracle nor expected causal labels. The delivery contract
states what correct bytes look like and carries no causal labels. These inputs
and the executable acceptance check precede collection and diagnostic code.
This is a preregistered, separated oracle authored in the same investigation,
not a blind holdout or an independent reviewer.

**RED.** Run the baseline once. The delivery regression must fail with only
the two unplanned mismatches in A/B. The independent reject control C and the
healthy control D must satisfy the same regression at RED and GREEN. Seal the
baseline evidence and its diagnostic before preparing the correction. Test
the competing explanations that matching output implies a common cause and
that native success implies correct delivery.

**GREEN.** Change only the value of the shared source identified by the
baseline trace to the delivery-contract bytes. The baseline fixture file
stays frozen; the corrected copy is reversible by using the original. Run one
new session per case with that copy. Compare all source digests and case
routing, and run the same regression. The before/after review may verify
only the shared candidate and only if the named controls keep their outcomes.
The known independent cause remains trace-supported without its own intervention.

**Stop.** Four baseline and four corrected native sessions at most. No retry
or replacement session after a launch. Evidence-only replay does not start
sessions. If RED is absent or not interpretable, record the exact failure and a
competing explanation; do not edit the oracle or broaden the run. Publish only
the allowlisted fixtures, compact evidence, checks, and report. Verify the
published branch SHA and remote validation, then stop for operator review.
