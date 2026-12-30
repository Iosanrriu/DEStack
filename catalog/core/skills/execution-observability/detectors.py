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
        return self._findings(signals, sample)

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
