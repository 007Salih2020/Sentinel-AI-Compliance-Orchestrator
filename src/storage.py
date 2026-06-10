"""File-backed report storage."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from src.config import Settings, get_settings
from src.models import AssessmentRun, AssessmentSummary


class AssessmentRepository:
    """Persist and retrieve assessment runs from the local filesystem."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.settings.reports_dir.mkdir(parents=True, exist_ok=True)

    def save(self, run: AssessmentRun) -> None:
        serialized = run.model_dump(mode="json")
        with self.settings.latest_report_file.open("w", encoding="utf-8") as handle:
            json.dump(serialized, handle, indent=2)

        history = self.list_runs()
        history = [existing for existing in history if existing.run_id != run.run_id]
        history.insert(0, run)
        trimmed = history[: self.settings.max_assessment_history]
        with self.settings.run_history_file.open("w", encoding="utf-8") as handle:
            json.dump([item.model_dump(mode="json") for item in trimmed], handle, indent=2)

        run_file = self.settings.reports_dir / f"{run.run_id}.json"
        with run_file.open("w", encoding="utf-8") as handle:
            json.dump(serialized, handle, indent=2)

    def get_latest(self) -> AssessmentRun | None:
        if not self.settings.latest_report_file.exists():
            return None
        with self.settings.latest_report_file.open("r", encoding="utf-8") as handle:
            return AssessmentRun.model_validate(json.load(handle))

    def list_runs(self) -> List[AssessmentRun]:
        if not self.settings.run_history_file.exists():
            return []
        with self.settings.run_history_file.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return [AssessmentRun.model_validate(item) for item in payload]

    def list_summaries(self) -> List[AssessmentSummary]:
        return [
            AssessmentSummary(
                run_id=run.run_id,
                timestamp=run.timestamp,
                overall_score=run.overall_score,
                critical_gap_count=run.critical_gap_count,
                control_count=run.control_count,
                status=run.status,
            )
            for run in self.list_runs()
        ]

