"""Assessment orchestration layer."""

from __future__ import annotations

import logging
from typing import List

from src.ai.openai_client import ComplianceAI
from src.compliance.gap_analyzer import GapAnalyzer
from src.compliance.policy_evaluator import PolicyEvaluator
from src.compliance.scoring_engine import ScoringEngine
from src.config import Settings, get_settings
from src.models import AssessmentRequest, AssessmentRun, AssessmentStatus, Framework
from src.sentinel.client import SentinelClient
from src.storage import AssessmentRepository
from src.utils.logging import AuditLogger


logger = logging.getLogger(__name__)


class AssessmentOrchestrator:
    """Run deterministic analysis, score controls, and generate narratives."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.repository = AssessmentRepository(self.settings)
        self.audit_logger = AuditLogger(self.settings.audit_log_file)
        self.policy_evaluator = PolicyEvaluator(self.settings)
        self.sentinel_client = SentinelClient(self.settings)
        self.gap_analyzer = GapAnalyzer(
            client=self.sentinel_client,
            policy_evaluator=self.policy_evaluator,
            settings=self.settings,
        )
        self.scoring_engine = ScoringEngine(self.settings)
        self.ai_client = ComplianceAI(self.settings)

    async def run(self, request: AssessmentRequest | None = None) -> AssessmentRun:
        request = request or AssessmentRequest()
        frameworks = request.frameworks or [Framework(item) for item in self.settings.default_frameworks]

        self.audit_logger.write(
            "assessment_started",
            {
                "frameworks": [framework.value for framework in frameworks],
                "mock_mode": self.settings.mock_mode,
            },
        )

        try:
            findings = await self.gap_analyzer.run_all_checks()
            scores = self.scoring_engine.calculate_scores(findings=findings, frameworks=frameworks)
            narratives = [
                await self.ai_client.generate_narrative(score.control_id, score.framework, score, findings)
                for score in scores
            ]
            evidence_catalog = self.policy_evaluator.collect_policy_evidence()

            run = AssessmentRun(
                status=AssessmentStatus.SUCCESS,
                gaps=findings,
                scores=scores,
                narratives=narratives,
                evidence_catalog=evidence_catalog,
                frameworks_covered=frameworks,
                metadata={
                    "mock_mode": self.settings.mock_mode,
                    "workspace_id": self.settings.sentinel_workspace_id or "mock-workspace",
                    "assessment_scope": "Sentinel telemetry plus AI governance policy evidence",
                },
            )
            self.repository.save(run)
            self.audit_logger.write(
                "assessment_completed",
                {
                    "run_id": run.run_id,
                    "overall_score": run.overall_score,
                    "critical_gap_count": run.critical_gap_count,
                },
            )
            return run
        except Exception as exc:
            logger.exception("Assessment execution failed: %s", exc)
            self.audit_logger.write("assessment_failed", {"error": str(exc)})
            raise

    async def latest_or_run(self) -> AssessmentRun:
        latest = self.repository.get_latest()
        if latest is not None:
            return latest
        return await self.run()

    def list_history(self) -> List[AssessmentRun]:
        return self.repository.list_runs()

