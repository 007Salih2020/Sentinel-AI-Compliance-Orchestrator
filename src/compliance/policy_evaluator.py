"""Deterministic policy evidence checks for AI governance."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import List

from src.config import Settings, get_settings
from src.models import EvidenceRecord, Framework, GapFinding, GapType, RiskLevel


logger = logging.getLogger(__name__)


class PolicyEvaluator:
    """Validate policy artifacts that support governance controls."""

    REQUIRED_SECTIONS = {
        "purpose",
        "scope",
        "risk_management",
        "human_oversight",
        "data_handling",
        "monitoring",
        "approval",
    }

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def collect_policy_evidence(self) -> List[EvidenceRecord]:
        policy = self._load_policy()
        evidence = EvidenceRecord(
            id=policy.get("evidence_id", "POLICY-AI-001"),
            source="AI policy artifact",
            evidence_type="governance_policy",
            summary=f"{policy['title']} version {policy['version']} approved by {policy['approved_by']}",
            attributes={
                "policy_id": policy["policy_id"],
                "version": policy["version"],
                "last_reviewed": policy["last_reviewed"],
                "next_review_due": policy["next_review_due"],
            },
        )
        return [evidence]

    def evaluate(self) -> List[GapFinding]:
        policy = self._load_policy()
        findings: List[GapFinding] = []

        sections_present = {section.strip().lower() for section in policy["sections"]}
        missing_sections = sorted(self.REQUIRED_SECTIONS - sections_present)
        if missing_sections:
            findings.append(
                GapFinding(
                    control_id="ISO27001-A.5.1",
                    framework=Framework.ISO27001,
                    gap_type=GapType.POLICY_MISSING,
                    description="AI policy artifact is missing required governance sections.",
                    evidence={
                        "policy_id": policy["policy_id"],
                        "missing_sections": missing_sections,
                        "evidence_id": policy.get("evidence_id", "POLICY-AI-001"),
                    },
                    risk=RiskLevel.HIGH,
                    remediation="Update the AI policy and add the missing governance sections before the next review cycle.",
                )
            )

        last_reviewed = datetime.fromisoformat(policy["last_reviewed"].replace("Z", "+00:00")).astimezone(UTC)
        days_since_review = (datetime.now(UTC) - last_reviewed).days
        if days_since_review > self.settings.policy_review_threshold_days:
            findings.append(
                GapFinding(
                    control_id="ISO27001-A.5.1",
                    framework=Framework.ISO27001,
                    gap_type=GapType.POLICY_STALE,
                    description=f"AI policy review is overdue by {days_since_review - self.settings.policy_review_threshold_days} days.",
                    evidence={
                        "policy_id": policy["policy_id"],
                        "days_since_review": days_since_review,
                        "threshold_days": self.settings.policy_review_threshold_days,
                        "evidence_id": policy.get("evidence_id", "POLICY-AI-001"),
                    },
                    risk=RiskLevel.MEDIUM,
                    remediation="Perform the scheduled policy review, re-approve the policy, and publish the updated version to governance stakeholders.",
                )
            )

        logger.info("Policy evaluation completed. findings=%s", len(findings))
        return findings

    def _load_policy(self) -> dict:
        policy_file = Path(self.settings.ai_policy_file)
        if not policy_file.exists():
            raise FileNotFoundError(f"AI policy file not found: {policy_file}")
        with policy_file.open("r", encoding="utf-8") as handle:
            return json.load(handle)

