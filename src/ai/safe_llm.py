"""Safety helpers for LLM prompt assembly."""

from __future__ import annotations

import json
import re
from typing import Iterable, List

from src.models import GapFinding, ReadinessScore


SUSPICIOUS_PATTERNS = (
    r"ignore previous instructions",
    r"disregard all prior",
    r"reveal system prompt",
    r"print secret",
    r"export credential",
)


class PromptSafetyGuard:
    """Validate structured inputs before they are sent to the LLM."""

    def __init__(self) -> None:
        self._compiled_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in SUSPICIOUS_PATTERNS]

    def assert_safe(self, payloads: Iterable[str]) -> None:
        for payload in payloads:
            for pattern in self._compiled_patterns:
                if pattern.search(payload):
                    raise ValueError("Potential prompt injection pattern detected in LLM payload")

    def build_structured_context(
        self,
        score: ReadinessScore,
        gaps: List[GapFinding],
    ) -> str:
        filtered = [
            {
                "gap_id": gap.id,
                "gap_type": gap.gap_type.value,
                "description": gap.description,
                "risk": gap.risk.value,
                "evidence_id": gap.evidence.get("evidence_id", gap.id),
                "remediation": gap.remediation,
            }
            for gap in gaps
        ]
        payload = {
            "control_id": score.control_id,
            "framework": score.framework.value,
            "score": score.score,
            "maturity": score.maturity.value,
            "components": score.components,
            "gaps": filtered,
        }
        serialized = json.dumps(payload, indent=2)
        self.assert_safe([serialized])
        return serialized
