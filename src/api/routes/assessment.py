"""Assessment API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from src.models import AssessmentRequest, AssessmentRun, AssessmentSummary
from src.orchestrator import AssessmentOrchestrator


router = APIRouter(prefix="/api/v1", tags=["assessment"])


def get_orchestrator() -> AssessmentOrchestrator:
    return AssessmentOrchestrator()


@router.post("/run", response_model=AssessmentRun, status_code=status.HTTP_201_CREATED)
async def run_assessment(
    request: AssessmentRequest,
    orchestrator: AssessmentOrchestrator = Depends(get_orchestrator),
) -> AssessmentRun:
    return await orchestrator.run(request)


@router.get("/latest", response_model=AssessmentRun)
async def get_latest_assessment(
    orchestrator: AssessmentOrchestrator = Depends(get_orchestrator),
) -> AssessmentRun:
    return await orchestrator.latest_or_run()


@router.get("/history", response_model=list[AssessmentSummary])
async def get_assessment_history(
    orchestrator: AssessmentOrchestrator = Depends(get_orchestrator),
) -> list[AssessmentSummary]:
    return orchestrator.repository.list_summaries()


@router.get("/controls")
async def get_controls(
    orchestrator: AssessmentOrchestrator = Depends(get_orchestrator),
) -> list[dict]:
    return [control.model_dump(mode="json") for control in orchestrator.scoring_engine.control_definitions]


@router.get("/runs/{run_id}", response_model=AssessmentRun)
async def get_run_by_id(
    run_id: str,
    orchestrator: AssessmentOrchestrator = Depends(get_orchestrator),
) -> AssessmentRun:
    for run in orchestrator.list_history():
        if run.run_id == run_id:
            return run
    raise HTTPException(status_code=404, detail=f"Assessment run '{run_id}' was not found")

