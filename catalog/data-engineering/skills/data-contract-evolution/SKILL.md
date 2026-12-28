---
name: data-contract-evolution
description: Assess and roll out changes to shared data schemas or contracts while active readers, writers and retained data span versions. Use for compatibility direction, field and semantic changes, versioning and migration sequencing, not for late-data checkpoint design or private refactors.
---

# Data contract evolution

**Inputs:** current and proposed contracts, wire/storage format and reader
behavior, active writer/reader versions, retained data, rollback and retirement
requirements. Return a directional compatibility decision with concrete examples
and a rollout or versioning plan for any incompatible combination.

Apply PStack's `boundary-discipline` and `prove-it-works` to consumer-facing
guarantees. Use the actual format and client behavior; registry acceptance
alone is not evidence that users see the same values.

1. Enumerate required writer → reader pairs, including old retained data and
   rollback paths. State explicitly whether new readers must read old data
   and whether old readers must read new data. Check every still-supported
   version if compatibility is transitive.
2. For each pair, check what valid writer payloads the reader rejects and
   what successfully decoded payloads change meaning. Check missing versus
   explicit null, defaults (who applies them and when), unknown fields, enums,
   and type/range changes as relevant. Check units, identifiers, keys, grain
   and interpretation separately. A rename needs a verified alias or a
   transition that preserves both names; similar names or types prove nothing.
3. Keep an incompatible change off the existing interface. Prefer an
   expand → migrate → contract transition when both representations can
   coexist, otherwise use an explicitly versioned interface. Name deployment
   order, how dual values stay consistent, any backfill, and the observable
   gate for removing the old representation. Keep rollback viable until that
   gate closes.
4. Test representative old records and boundary values against actual readers
   where available. Include each required direction and at least one breaking
   counterexample. Stop when every required combination preserves the
   contract through rollout, or report the specific blocker and who must
   decide it. Do not silently assume unknown readers tolerate new fields.

Pilot; compatibility rules and defaults vary by format and client. This is not
a registry implementation or authority to retire a publicly consumed version.
