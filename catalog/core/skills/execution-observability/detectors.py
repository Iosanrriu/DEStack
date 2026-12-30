"""In-process detector inputs and decisions. No transport, schema, or enforcement."""

from dataclasses import dataclass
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


@dataclass(frozen=True)
class Finding:
    code: str
    action: str
    first_at: int
    detected_at: int


class Observer:
    """Track a single execution in source order; return decisions without side effects."""

    def __init__(self):
        self._terminal = False

    def observe(self, sample: Observation) -> tuple[Finding, ...]:
        mandatory = [violation.value for violation in sample.violations]
        if self._terminal and sample.provider_activity:
            mandatory.append("post_terminal_provider")
        self._terminal |= sample.terminal
        return tuple(Finding(code, "contain", sample.at, sample.at) for code in mandatory)
