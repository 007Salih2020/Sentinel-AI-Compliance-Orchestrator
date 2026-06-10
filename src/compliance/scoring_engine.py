"""Deterministic readiness scoring."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from src.config import Settings, get_settings
from src.models import ControlDefinition, Framework, GapFinding, GapType, MaturityBand, ReadinessScore, RiskLevel


class ScoringEngine:
    """Compute deterministic 0-100 readiness scores."""

    DEDUCTIONS: Dict[GapType, int] = {
        GapType.MISSING_LOG: 30,
        GapType.STALE_INGESTION: 20,
        GapType.HEALTH_FAILURE: 15,
        GapType.NO_INCIDENTS: 15,
        GapType.RETENTION_ISSUE: 10,
        GapType.POLICY_MISSING: 35,
        GapType.POLICY_STALE: 15,
    }

    RISK_MULTIPLIER: Dict[RiskLevel, float] = {
        RiskLevel.CRITICAL: 1.3,
        RiskLevel.HIGH: 1.15,
        RiskLevel.MEDIUM: 1.0,
        RiskLevel.LOW: 0.75,
    }

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.control_definitions = self._load_control_definitions(self.settings.control_mapping_dir)

    def calculate_scores(
        self,
        findings: List[GapFinding],
        frameworks: List[Framework] | None = None,
    ) -> List[ReadinessScore]:
        requested_frameworks = set(frameworks or [control.framework for control in self.control_definitions])
        scores: List[ReadinessScore] = []
        for control in self.control_definitions:
            if control.framework not in requested_frameworks:
                continue
            scores.append(self.calculate_control_score(control, findings))
        return scores

    def calculate_control_score(
        self,
        control: ControlDefinition,
        findings: List[GapFinding],
    ) -> ReadinessScore:
        relevant_findings = [finding for finding in findings if self._finding_applies_to_control(finding, control)]

        log_coverage = 100
        freshness = 100
        monitoring = 100
        governance = 100

        for finding in relevant_findings:
            deduction = self.DEDUCTIONS.get(finding.gap_type, 10)
            weighted_deduction = int(round(deduction * self.RISK_MULTIPLIER[finding.risk]))

            if finding.gap_type in {GapType.MISSING_LOG, GapType.RETENTION_ISSUE}:
                log_coverage = max(0, log_coverage - weighted_deduction)
            elif finding.gap_type in {GapType.STALE_INGESTION, GapType.HEALTH_FAILURE}:
                freshness = max(0, freshness - weighted_deduction)
                monitoring = max(0, monitoring - max(5, weighted_deduction // 2))
            elif finding.gap_type == GapType.NO_INCIDENTS:
                monitoring = max(0, monitoring - weighted_deduction)
            elif finding.gap_type in {GapType.POLICY_MISSING, GapType.POLICY_STALE}:
                governance = max(0, governance - weighted_deduction)

        if control.policy_artifact_required:
            components = {
                "policy_governance": governance,
                "evidence_quality": min(100, governance + 5 if governance < 100 else governance),
                "review_cadence": governance,
            }
        else:
            components = {
                "log_coverage": log_coverage,
                "ingestion_freshness": freshness,
                "monitoring_coverage": monitoring,
                "retention_readiness": int(round((log_coverage + freshness) / 2)),
            }

        final_score = int(round(sum(components.values()) / len(components)))
        confidence = self._calculate_confidence(relevant_findings)

        if relevant_findings:
            explanation = (
                f"{len(relevant_findings)} deterministic findings affected {control.control_id}. "
                f"Primary deductions were applied to {', '.join(components.keys())}."
            )
        else:
            explanation = f"No deterministic gaps were found for {control.control_id} during this assessment."

        return ReadinessScore(
            control_id=control.control_id,
            framework=control.framework,
            score=final_score,
            maturity=self._to_maturity(final_score),
            components={name: int(value) for name, value in components.items()},
            confidence=confidence,
            explanation=explanation,
        )

    def _calculate_confidence(self, findings: List[GapFinding]) -> int:
        if not findings:
            return 93
        base_confidence = 88
        penalty = min(18, len(findings) * 3)
        return max(70, base_confidence - penalty)

    def _finding_applies_to_control(
        self,
        finding: GapFinding,
        control: ControlDefinition,
    ) -> bool:
        if finding.control_id == control.control_id:
            return True

        if finding.gap_type not in control.relevant_gap_types:
            return False

        if control.policy_artifact_required:
            return finding.gap_type in {GapType.POLICY_MISSING, GapType.POLICY_STALE}

        evidence_targets = {
            str(finding.evidence.get("table", "")),
            str(finding.evidence.get("data_type", "")),
        }
        evidence_targets.discard("")

        if evidence_targets and evidence_targets.intersection(control.monitored_tables):
            return True

        if finding.gap_type in {GapType.HEALTH_FAILURE, GapType.NO_INCIDENTS}:
            return True

        if control.family in {"Logging", "Audit and Accountability"} and finding.gap_type in {
            GapType.MISSING_LOG,
            GapType.STALE_INGESTION,
            GapType.RETENTION_ISSUE,
        }:
            return True

        return False

    def _to_maturity(self, score: int) -> MaturityBand:
        if score < 40:
            return MaturityBand.NOT_READY
        if score < 70:
            return MaturityBand.PARTIAL
        if score < 90:
            return MaturityBand.MOSTLY_READY
        return MaturityBand.AUDIT_READY

    def _load_control_definitions(self, control_dir: Path) -> List[ControlDefinition]:
        definitions: List[ControlDefinition] = []
        for json_file in sorted(control_dir.glob("*.json")):
            with json_file.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            for entry in payload:
                definitions.append(ControlDefinition.model_validate(entry))
        return definitions
