"""In-process detector inputs and decisions. No transport, schema, or enforcement."""

from collections.abc import Mapping
from dataclasses import dataclass, field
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


class Observer:
    """Track a single execution in source order; return decisions without side effects."""

    def __init__(self, policy: Policy = Policy()):
        self._policy = policy
        self._terminal = False
        self._samples = 0
        self._windows: dict[str, Window] = {}
        self._previous_metrics: Mapping[str, int] = {}
        self._accepted: set[str] = set()
        self._last_progress: int | None = None
        self._previous_operation: tuple[str, str | None] | None = None
        self._repeat_count = 0

    def observe(self, sample: Observation) -> tuple[Finding, ...]:
        mandatory = [violation.value for violation in sample.violations]
        if self._terminal and sample.provider_activity:
            mandatory.append("post_terminal_provider")
        self._terminal |= sample.terminal
        if mandatory or self._terminal:
            self._windows.clear()
            return tuple(Finding(code, "contain", sample.at, sample.at) for code in mandatory)

        self._samples += 1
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
        self._previous_metrics = dict(sample.metrics)
        signals.update(self._progress_signals(sample))
        return self._findings(signals, sample)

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
            signals["consumption_per_criterion"] = (None if sample.consumption is None or not covered
                                                    else sample.consumption > allowance)
        return signals

    def _findings(self, signals, sample):
        findings = []
        for code, active in signals.items():
            window = self._windows.get(code)
            if active is False:
                if window is not None and not window.closed:
                    findings.append(Finding(code, "resolved", window.at, sample.at))
                self._windows.pop(code, None)
                continue
            if (window is None and active is None) or (window is not None and window.closed):
                continue

            opened = window is None
            if opened:
                window = self._windows[code] = Window(sample.at, self._samples)
            expired = (sample.at - window.at >= self._policy.window_seconds
                       or self._samples - window.sample_number + 1 >= self._policy.window_samples)
            if expired or not sample.headroom:
                window.closed = True
                action = "review" if active else "inconclusive"
            elif opened:
                action = "observe"
            else:
                continue
            findings.append(Finding(code, action, window.at, sample.at))
        return tuple(findings)
