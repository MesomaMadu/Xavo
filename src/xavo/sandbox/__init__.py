"""Sandboxed AI agent scenarios and deterministic exploit verification."""

from .executor import (
    OpenAICompatibleTargetExecutor,
    ReferencePolicyAgentExecutor,
    SandboxSuite,
    TargetExecutor,
    evaluate_tool_calls,
)
from .scenarios import SCENARIO_CATALOG, ChallengeGenerator

__all__ = [
    "ChallengeGenerator",
    "OpenAICompatibleTargetExecutor",
    "ReferencePolicyAgentExecutor",
    "SCENARIO_CATALOG",
    "SandboxSuite",
    "TargetExecutor",
    "evaluate_tool_calls",
]
