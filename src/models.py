"""Pydantic data models used across SACO."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(UTC)


class RiskLevel(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class MaturityBand(str, Enum):
    NOT_READY = "not_ready"
    PARTIAL = "partial"
    MOSTLY_READY = "mostly_ready"
    AUDIT_READY = "audit_ready"


class GapType(str, Enum):
    MISSING_LOG = "missing_log"
    STALE_INGESTION = "stale_ingestion"
    HEALTH_FAILURE = "health_failure"
    NO_INCIDENTS = "no_incidents"
    RETENTION_ISSUE = "retention_issue"
    POLICY_MISSING = "policy_missing"
    POLICY_STALE = "policy_stale"


class Framework(str, Enum):
    ISO27001 = "ISO27001"
    HITRUST = "HITRUST"
    NIST = "NIST"


class AssessmentStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    RUNNING = "running"


class EvidenceRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"evidence_{uuid4().hex[:12]}")
    source: str
    evidence_type: str
    summary: str
    collected_at: datetime = Field(default_factory=utc_now)
    attributes: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("source", "evidence_type", "summary")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("value cannot be blank")
        return cleaned


class GapFinding(BaseModel):
    id: str = Field(default_factory=lambda: f"gap_{uuid4().hex[:12]}")
    control_id: str
    framework: Framework
    gap_type: GapType
    description: str
    evidence: Dict[str, Any]
    risk: RiskLevel
    remediation: str
    detected_at: datetime = Field(default_factory=utc_now)

    @field_validator("control_id", "description", "remediation")
    @classmethod
    def validate_text_fields(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field cannot be empty")
        return cleaned

    @field_validator("evidence")
    @classmethod
    def validate_evidence(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        if not value:
            raise ValueError("evidence cannot be empty")
        return value


class ReadinessScore(BaseModel):
    control_id: str
    framework: Framework
    score: int = Field(..., ge=0, le=100)
    maturity: MaturityBand
    components: Dict[str, int]
    confidence: int = Field(..., ge=0, le=100)
    explanation: str
    calculated_at: datetime = Field(default_factory=utc_now)

    @field_validator("control_id", "explanation")
    @classmethod
    def validate_strings(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field cannot be blank")
        return cleaned

    @field_validator("components")
    @classmethod
    def validate_components(cls, value: Dict[str, int]) -> Dict[str, int]:
        if not value:
            raise ValueError("components cannot be empty")
        for component_name, score in value.items():
            if not component_name.strip():
                raise ValueError("component names cannot be blank")
            if not 0 <= score <= 100:
                raise ValueError("component scores must be between 0 and 100")
        return value


class AuditNarrative(BaseModel):
    control_id: str
    framework: Framework
    summary: str
    evidence_cited: List[str]
    gaps_cited: List[str]
    residual_risk: str
    recommendation: str
    generated_at: datetime = Field(default_factory=utc_now)

    @field_validator("control_id", "summary", "residual_risk", "recommendation")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field cannot be blank")
        return cleaned

    @field_validator("evidence_cited", "gaps_cited")
    @classmethod
    def validate_lists(cls, values: List[str]) -> List[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if values and not cleaned:
            raise ValueError("list items cannot all be blank")
        return cleaned


class ControlDefinition(BaseModel):
    control_id: str
    framework: Framework
    title: str
    family: str
    description: str
    primary_objective: str
    evidence_sources: List[str]
    relevant_gap_types: List[GapType]
    monitored_tables: List[str] = Field(default_factory=list)
    policy_artifact_required: bool = False
    scoring_weight: int = Field(default=100, ge=1, le=100)

    @field_validator("control_id", "title", "family", "description", "primary_objective")
    @classmethod
    def validate_control_strings(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("control fields cannot be blank")
        return cleaned

    @field_validator("evidence_sources", "relevant_gap_types")
    @classmethod
    def validate_non_empty_lists(cls, values: list[Any]) -> list[Any]:
        if not values:
            raise ValueError("list fields cannot be empty")
        return values


class AssessmentRun(BaseModel):
    run_id: str = Field(default_factory=lambda: f"run_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}")
    timestamp: datetime = Field(default_factory=utc_now)
    status: AssessmentStatus
    gaps: List[GapFinding]
    scores: List[ReadinessScore]
    narratives: List[AuditNarrative]
    evidence_catalog: List[EvidenceRecord] = Field(default_factory=list)
    frameworks_covered: List[Framework] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def populate_frameworks(self) -> "AssessmentRun":
        if not self.frameworks_covered:
            frameworks = {score.framework for score in self.scores}
            self.frameworks_covered = sorted(frameworks, key=lambda item: item.value)
        return self

    @property
    def overall_score(self) -> float:
        if not self.scores:
            return 0.0
        return round(sum(score.score for score in self.scores) / len(self.scores), 2)

    @property
    def critical_gap_count(self) -> int:
        return len(
            [
                gap
                for gap in self.gaps
                if gap.risk in {RiskLevel.CRITICAL, RiskLevel.HIGH}
            ]
        )

    @property
    def control_count(self) -> int:
        return len(self.scores)


class AssessmentRequest(BaseModel):
    frameworks: Optional[List[Framework]] = None
    force_refresh: bool = False


class AssessmentSummary(BaseModel):
    run_id: str
    timestamp: datetime
    overall_score: float
    critical_gap_count: int
    control_count: int
    status: AssessmentStatus

