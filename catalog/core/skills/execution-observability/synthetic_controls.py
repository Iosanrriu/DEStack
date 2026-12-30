"""Run fixed, hand-labeled workloads without a harness or provider."""

from collections import Counter
import json

from detectors import Metric, Observation, Observer, Policy, Violation


NO_COMPLETION = frozenset()
PARTITION = frozenset({"partition-4"})
METRICS = Policy(metrics={"context": Metric(above=400), "result_bytes": Metric(above=200),
                          "latency_ms": Metric(above=150), "rows_per_second": Metric(below=50)},
                 criteria=PARTITION, window_seconds=5, window_samples=4)


def metric_sample(at, context=200, result_bytes=160, latency_ms=140,
                  rows_per_second=70, accepted=NO_COMPLETION, violations=()):
    return Observation(at, violations=violations, metrics={
        "context": context, "result_bytes": result_bytes, "latency_ms": latency_ms,
        "rows_per_second": rows_per_second,
    }, headroom=True, accepted=accepted)


def scenarios():
    yield "normal_growth", METRICS, [
        metric_sample(0), metric_sample(2, context=290),
        metric_sample(4, context=399, accepted=PARTITION),
    ], []
    yield "productive_but_large_results", METRICS, [
        metric_sample(0, result_bytes=700), metric_sample(2, result_bytes=650, accepted=PARTITION),
        metric_sample(5, result_bytes=500),
    ], [("above:result_bytes", "observe", 0), ("above:result_bytes", "review", 5)]
    yield "repeated_merge_without_progress", Policy(
        repeat_attempts=3, window_seconds=5, window_samples=2
    ), [
        Observation(at, operation=("merge:p4", "same-error"), accepted=NO_COMPLETION, headroom=True)
        for at in range(4)
    ], [("repeated_operation", "observe", 2), ("repeated_operation", "review", 3)]
    yield "transient_latency", METRICS, [
        metric_sample(0, latency_ms=180), metric_sample(2, latency_ms=156), metric_sample(4),
    ], [("above:latency_ms", "observe", 0), ("above:latency_ms", "resolved", 4)]
    yield "persistent_low_throughput", METRICS, [
        metric_sample(at, rows_per_second=30) for at in (0, 1, 2, 3)
    ], [("below:rows_per_second", "observe", 0), ("below:rows_per_second", "review", 3)]
    yield "hard_limit_during_observation", METRICS, [
        metric_sample(0, context=450),
        metric_sample(1, context=501, violations=(Violation.HARD_CONTEXT,)),
    ], [("above:context", "observe", 0), ("hard_context_budget", "contain", 1)]
    yield "provider_after_terminal", Policy(), [
        Observation(0, provider_activity=True), Observation(1, terminal=True),
        Observation(2), Observation(3, provider_activity=True),
    ], [("post_terminal_provider", "contain", 3)]
    yield "missing_latency_at_deadline", Policy(
        metrics={"latency_ms": Metric(above=150)}, window_seconds=5, window_samples=4,
    ), [
        Observation(0, metrics={"latency_ms": 180}, headroom=True), Observation(5, headroom=True),
    ], [("above:latency_ms", "observe", 0), ("missing_metric:latency_ms", "inconclusive", 5),
        ("above:latency_ms", "inconclusive", 5)]
    yield "unauthorized_concurrent_session", Policy(), [
        Observation(0), Observation(1, violations=(Violation.SESSION,)),
    ], [("unauthorized_session", "contain", 1)]
    yield "watermark_stall", Policy(stall_seconds=4, criteria=PARTITION), [
        Observation(0, accepted=PARTITION), Observation(3, accepted=PARTITION),
        Observation(4, accepted=NO_COMPLETION),
    ], [("stalled_progress", "review", 4)]
    yield "spend_without_new_acceptance", Policy(
        criteria=PARTITION, startup_allowance=100, per_criterion_allowance=50,
    ), [
        Observation(0, accepted=NO_COMPLETION, consumption=100),
        Observation(1, accepted=PARTITION, consumption=150),
        Observation(2, accepted=PARTITION, consumption=151),
    ], [("consumption_per_criterion", "review", 2)]


def compare(expected, observed):
    expected_kinds = Counter((code, action) for code, action, _ in expected)
    observed_kinds = Counter((code, action) for code, action, _ in observed)
    extra = observed_kinds - expected_kinds
    missed = (expected_kinds - observed_kinds).total()
    return {
        "false_positive_findings": extra.total(),
        "missed_findings": missed,
        "unnecessary_interventions": sum(count for (_, action), count in extra.items()
                                         if action in ("review", "contain")),
        "timing_errors": (Counter(expected) - Counter(observed)).total() - missed,
    }


def evaluate():
    totals = Counter()
    latency = {"contain": [], "review": []}
    cases = {}
    for name, policy, samples, expected in scenarios():
        observer = Observer(policy)
        findings = [finding for sample in samples for finding in observer.observe(sample)]
        findings.extend(observer.finish())
        observed = [(f.code, f.action, f.detected_at) for f in findings]
        scores = compare(expected, observed)
        totals.update(scores)
        for finding in findings:
            if finding.action in latency:
                latency[finding.action].append(finding.detected_at - finding.first_at)
        cases[name] = {"expected": expected, "observed": observed, **scores}
    return {**totals, "cases": cases,
            "max_containment_latency_seconds": max(latency["contain"], default=None),
            "max_review_latency_seconds": max(latency["review"], default=None)}


if __name__ == "__main__":
    result = evaluate()
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(any(result[key] for key in
                        ("false_positive_findings", "missed_findings", "timing_errors")))
