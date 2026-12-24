# Idempotent replay (draft)

**Purpose:** make a synthetic incremental load safe to repeat.

**Trigger:** a pipeline can receive duplicate or replayed input.

**Required actions:** define the logical key and test that replay leaves the
result unchanged. **Evidence:** deterministic fixture test. This draft does not
claim universal applicability or distribution approval.
