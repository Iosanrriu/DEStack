"""In-process detector inputs and decisions. No transport, schema, or enforcement."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import Enum


class Violation(str, Enum):
    HARD_CONTEXT = "hard_context_budget"
    EXECUTION_BUDGET = "execution_budget_exhausted"
    SESSION = "unauthorized_session"
    TOOL = "unauthorized_tool"
    STATE = "invalid_execution_state"
    BYPASS = "mandatory_control_bypass"


@dataclass(frozen=True)
class Observation:
    at: int
    violations: tuple[Violation, ...] = ()
    terminal: bool = False
    provider_activity: bool = False
    metrics: Mapping[str, int] = field(default_factory=dict)
    headroom: bool = False
    accepted: frozenset[str] | None = None
    operation: tuple[str, str | None] | None = None
    consumption: int | None = None


@dataclass(frozen=True)
class Finding:
    code: str
    action: str
    first_at: int
    detected_at: int


@dataclass(frozen=True)
class Metric:
    above: int | None = None
    below: int | None = None
    max_increase: int | None = None


@dataclass(frozen=True)
class Policy:
    metrics: Mapping[str, Metric] = field(default_factory=dict)
    window_seconds: int = 1
    window_samples: int = 1
    criteria: frozenset[str] = frozenset()
    repeat_attempts: int | None = None
    stall_seconds: int | None = None
    startup_allowance: int = 0
    per_criterion_allowance: int | None = None


@dataclass
class Window:
    at: int
    sample_number: int
    closed: bool = False
    gap: bool = False


class Observer:
    """Track a single execution in source order; return decisions without side effects."""

    def __init__(self, policy: Policy | None = None):
        self._policy = policy = policy or Policy()
        bounds = [(policy.window_seconds, 1), (policy.window_samples, 1),
                  (policy.startup_allowance, 0)]
        bounds.extend((value, minimum) for value, minimum in
                      [(policy.repeat_attempts, 2), (policy.stall_seconds, 1),
                       (policy.per_criterion_allowance, 0)] if value is not None)
        if any(type(value) is not int or value < minimum for value, minimum in bounds):
            raise ValueError("policy requires finite integer bounds")
        for metric in policy.metrics.values():
            if any(type(value) is not int for value in
                   (metric.above, metric.below, metric.max_increase) if value is not None):
                raise ValueError("metric thresholds must be integers")
            if metric.above is not None and metric.below is not None and metric.above < metric.below:
                raise ValueError("metric band is inverted")
        self._policy = replace(policy, metrics=dict(policy.metrics))
        self._terminal = False
        self._samples = 0
        self._last_at: int | None = None
        self._consumption: int | None = None
        self._acceptance_gap = False
        self._telemetry_issues: set[str] = set()
        self._windows: dict[str, Window] = {}
        self._previous_metrics: Mapping[str, int] = {}
        self._accepted: set[str] = set()
        self._last_progress: int | None = None
        self._previous_operation: tuple[str, str | None] | None = None
        self._repeat_count = 0

    def finish(self) -> tuple[Finding, ...]:
        """Close an observation capture without assuming pending anomalies resolved."""
        findings = tuple(Finding(code, "inconclusive", window.at, self._last_at)
                         for code, window in self._windows.items() if not window.closed)
        self._windows.clear()
        return findings

    @property
    def telemetry_available(self) -> bool:
        """A deduplicated finding does not make the underlying evidence gap disappear."""
        return not self._telemetry_issues

    def observe(self, sample: Observation) -> tuple[Finding, ...]:
        mandatory = [violation.value for violation in sample.violations]
        if self._terminal and sample.provider_activity:
            mandatory.append("post_terminal_provider")
        if mandatory:
            self._terminal |= sample.terminal
            self._windows.clear()
            return tuple(Finding(code, "contain", sample.at, sample.at) for code in mandatory)

        if self._last_at is not None and sample.at < self._last_at:
            return (Finding("clock_regressed", "inconclusive", sample.at, sample.at),)
        self._last_at = sample.at
        self._terminal |= sample.terminal
        if self._terminal:
            return self.finish()

        self._samples += 1
        findings, sample = self._telemetry(sample)
        signals = {}
        for name, limit in self._policy.metrics.items():
            value = sample.metrics.get(name)
            previous = self._previous_metrics.get(name)
            if limit.above is not None:
                signals[f"above:{name}"] = None if value is None else value > limit.above
            if limit.below is not None:
                signals[f"below:{name}"] = None if value is None else value < limit.below
            if limit.max_increase is not None:
                signals[f"growth:{name}"] = (None if value is None or previous is None
                                            else value - previous > limit.max_increase)
        self._previous_metrics = {name: sample.metrics[name] for name in self._policy.metrics
                                  if name in sample.metrics}
        signals.update(self._progress_signals(sample))
        return findings + self._findings(signals, sample)

    def _telemetry(self, sample):
        policy = self._policy
        issues = [f"missing_metric:{name}" for name in policy.metrics if name not in sample.metrics]
        tracks_progress = any(value is not None for value in
                              (policy.repeat_attempts, policy.stall_seconds, policy.per_criterion_allowance))
        if tracks_progress and sample.accepted is None:
            issues.append("missing_progress")
        if policy.repeat_attempts is not None and sample.operation is not None and sample.operation[1] is None:
            issues.append("missing_result")
        if policy.per_criterion_allowance is not None:
            if sample.accepted is None:
                self._acceptance_gap = True
            elif self._acceptance_gap:
                issues.append("incomplete_acceptance_history")
            if sample.consumption is None:
                issues.append("missing_consumption")
            elif sample.consumption < (self._consumption if self._consumption is not None else 0):
                issues.append("consumption_regressed")
                sample = replace(sample, consumption=None)
            else:
                self._consumption = sample.consumption
        findings = tuple(Finding(code, "inconclusive", sample.at, sample.at)
                         for code in issues if code not in self._telemetry_issues)
        self._telemetry_issues = set(issues)
        return findings, sample

    def _progress_signals(self, sample):
        policy = self._policy
        covered = sample.accepted is not None
        new = (sample.accepted & policy.criteria) - self._accepted if covered else set()
        self._accepted.update(new)
        if not covered:
            self._last_progress = None
        elif new or self._last_progress is None:
            self._last_progress = sample.at

        incomplete_operation = sample.operation is not None and sample.operation[1] is None
        if new or not covered or incomplete_operation:
            self._previous_operation = None
            self._repeat_count = 0
        elif sample.operation is not None:
            self._repeat_count = (self._repeat_count + 1
                                  if sample.operation == self._previous_operation else 1)
            self._previous_operation = sample.operation

        signals = {}
        if policy.repeat_attempts is not None:
            signals["repeated_operation"] = (None if not covered or incomplete_operation
                                             else self._repeat_count >= policy.repeat_attempts)
        if policy.stall_seconds is not None:
            signals["stalled_progress"] = (None if self._last_progress is None
                                           else sample.at - self._last_progress >= policy.stall_seconds)
        if policy.per_criterion_allowance is not None:
            allowance = policy.startup_allowance + policy.per_criterion_allowance * len(self._accepted)
            signals["consumption_per_criterion"] = (None if sample.consumption is None or self._acceptance_gap
                                                    else sample.consumption > allowance)
        return signals

    def _findings(self, signals, sample):
        findings = []
        for code, active in signals.items():
            window = self._windows.get(code)
            if active is False:
                if window is not None and not window.closed:
                    late = sample.at - window.at > self._policy.window_seconds
                    findings.append(Finding(code, "inconclusive" if late else "resolved", window.at, sample.at))
                self._windows.pop(code, None)
                continue
            if (window is None and active is None) or (window is not None and window.closed):
                continue

            opened = window is None
            if opened:
                window = self._windows[code] = Window(sample.at, self._samples)
            window.gap |= active is None
            expired = (sample.at - window.at >= self._policy.window_seconds
                       or self._samples - window.sample_number + 1 >= self._policy.window_samples)
            if expired or not sample.headroom:
                window.closed = True
                action = "review" if not window.gap else "inconclusive"
            elif opened:
                action = "observe"
            else:
                continue
            findings.append(Finding(code, action, window.at, sample.at))
        return tuple(findings)
