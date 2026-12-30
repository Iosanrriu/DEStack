"""Trusted-host pilot inputs and execution-event v1 projections."""

from dataclasses import replace


def observe_step(observer, sample, *, clock, trusted_headroom):
    """Use host time and independently verified headroom for a detector sample."""
    now = clock()
    if type(now) is not int or now < 0:
        raise ValueError("trusted clock unavailable")
    return observer.observe(replace(
        sample, at=now, headroom=sample.headroom and trusted_headroom is True,
    ))


DISPATCH_REASONS = {
    "cache warming disabled": "cache_warming_disabled",
    "context or model limit": "context_or_model_limit",
    "cumulative token budget exceeded": "cumulative_token_budget_exceeded",
    "no P0 reservation for session": "missing_p0_reservation",
    "P0 accounting unresolved": "p0_accounting_unresolved",
    "P0 session is terminal or route differs from reservation": "p0_session_or_route_invalid",
}


def dispatch_block_event(row, *, run_id, evidence):
    """Project a persisted dispatcher decision; a blocked attempt has no send receipt."""
    if row["kind"] != "dispatch_blocked":
        raise ValueError("expected a dispatcher block")
    detail = row["detail"]
    identity = f"decision/{row['sequence']}"
    return {
        "version": 1, "producer": "context/dispatcher", "run_id": run_id,
        "event_id": identity, "kind": "governance_decision", "subject_id": identity,
        "session_id": row["session"], "revision": 0, "occurred_at": None,
        "observed_at": None, "evidence": [evidence],
        "data": {"decision": "blocked", "reason_code": DISPATCH_REASONS[detail["reason"]],
                 "target_id": detail["attempt"]},
    }
