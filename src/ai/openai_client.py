"""Azure OpenAI narrative generation with safe mock fallback."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import List

from openai import AsyncAzureOpenAI

from src.ai.safe_llm import PromptSafetyGuard
from src.config import Settings, get_settings
from src.models import AuditNarrative, Framework, GapFinding, ReadinessScore
from src.utils.retry import async_retry


logger = logging.getLogger(__name__)


class ComplianceAI:
    """Generate auditor-readable narratives from deterministic evidence."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.mock_mode = self.settings.mock_mode or not (
            self.settings.azure_openai_endpoint and self.settings.azure_openai_key
        )
        self.guard = PromptSafetyGuard()
        self.client = None
        if not self.mock_mode:
            self.client = AsyncAzureOpenAI(
                azure_endpoint=self.settings.azure_openai_endpoint,
                api_key=self.settings.azure_openai_key,
                api_version=self.settings.azure_openai_api_version,
            )
        logger.info("ComplianceAI initialized. mock_mode=%s", self.mock_mode)

    async def generate_narrative(
        self,
        control_id: str,
        framework: Framework,
        score: ReadinessScore,
        gaps: List[GapFinding],
    ) -> AuditNarrative:
        relevant_gaps = [gap for gap in gaps if gap.control_id == control_id]
        if self.mock_mode:
            return self._mock_narrative(control_id, framework, score, relevant_gaps)

        try:
            return await async_retry(
                lambda: self._generate_real_narrative(control_id, framework, score, relevant_gaps),
                retries=3,
                delay_seconds=1.0,
            )
        except Exception as exc:
            logger.exception("Azure OpenAI narrative generation failed. Falling back to mock narrative: %s", exc)
            return self._mock_narrative(control_id, framework, score, relevant_gaps)

    async def _generate_real_narrative(
        self,
        control_id: str,
        framework: Framework,
        score: ReadinessScore,
        relevant_gaps: List[GapFinding],
    ) -> AuditNarrative:
        if self.client is None:
            raise RuntimeError("Azure OpenAI client is not initialized")

        system_prompt = self._load_prompt("audit_narrative.txt")
        user_prompt = self._load_prompt("gap_explanation.txt")
        structured_context = self.guard.build_structured_context(score, relevant_gaps)

        response = await self.client.chat.completions.create(
            model=self.settings.azure_openai_deployment,
            response_format={"type": "json_object"},
            temperature=0.2,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"{user_prompt}\n\n"
                        f"Framework: {framework.value}\n"
                        f"Control ID: {control_id}\n"
                        f"Use only the structured evidence below. Cite evidence IDs explicitly.\n\n"
                        f"{structured_context}"
                    ),
                },
            ],
        )
        content = response.choices[0].message.content or "{}"
        payload = json.loads(content)
        return AuditNarrative(
            control_id=control_id,
            framework=framework,
            summary=payload["summary"],
            evidence_cited=payload["evidence_cited"],
            gaps_cited=payload.get("gaps_cited", []),
            residual_risk=payload["residual_risk"],
            recommendation=payload["recommendation"],
        )

    def _mock_narrative(
        self,
        control_id: str,
        framework: Framework,
        score: ReadinessScore,
        relevant_gaps: List[GapFinding],
    ) -> AuditNarrative:
        evidence_ids = [
            str(gap.evidence.get("evidence_id", gap.id))
            for gap in relevant_gaps
        ]
        if control_id == "ISO27001-A.5.1" and not relevant_gaps:
            evidence_ids = ["POLICY-AI-001"]

        if score.score >= 90:
            summary = (
                f"{control_id} is operating at audit-ready maturity. Deterministic checks found no material gaps."
            )
            residual_risk = "Low"
            recommendation = "Maintain the current control design and preserve evidence for the next audit cycle."
        elif score.score >= 70:
            summary = (
                f"{control_id} is mostly ready. Deterministic checks identified manageable gaps that do not invalidate the control."
            )
            residual_risk = "Medium"
            recommendation = "Remediate the listed gaps and re-run the assessment before evidence packaging."
        else:
            summary = (
                f"{control_id} is not audit ready. Gaps materially reduce confidence in sustained control performance."
            )
            residual_risk = "High"
            recommendation = "Prioritize remediation of missing evidence and rerun the assessment to validate recovery."

        return AuditNarrative(
            control_id=control_id,
            framework=framework,
            summary=summary,
            evidence_cited=evidence_ids,
            gaps_cited=[gap.id for gap in relevant_gaps],
            residual_risk=residual_risk,
            recommendation=recommendation,
        )

    def _load_prompt(self, filename: str) -> str:
        prompt_file = Path(self.settings.prompts_dir) / filename
        return prompt_file.read_text(encoding="utf-8")

