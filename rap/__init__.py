"""rap: predictive safety filters for LLM agents.

    from rap import EffectModel, Guard, SafetyFilter, ToolCall, load_policy

See docs/architecture.md for the formal frame and docs/modules.md for what each
module does and does not yet do.
"""
from .certlog import CertificateLog
from .compile import PolicyError, SafeSet, Violation, compile_policy, load_policy
from .effect_model import AbstractionError, EffectModel, ToolSpec
from .filter import Decision, Guard, SafetyFilter, Verdict
from .state import Effect, State, ToolCall

__version__ = "0.1.0.dev0"

__all__ = [
    "AbstractionError", "CertificateLog", "Decision", "Effect", "EffectModel", "Guard",
    "PolicyError", "SafeSet", "SafetyFilter", "State", "ToolCall", "ToolSpec", "Verdict",
    "Violation", "compile_policy", "load_policy",
]
