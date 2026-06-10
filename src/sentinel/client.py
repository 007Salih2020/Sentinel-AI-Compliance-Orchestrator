"""Microsoft Sentinel client with mock-first execution."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, List

from src.config import Settings, get_settings
from src.sentinel.kql_queries import get_query_name


logger = logging.getLogger(__name__)


def _parse_timestamp(raw_value: str) -> datetime:
    value = raw_value.replace("Z", "+00:00")
    return datetime.fromisoformat(value).astimezone(UTC)


class SentinelClient:
    """Execute KQL against either seeded data or Azure Log Analytics."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.mock_mode = self.settings.mock_mode or not self.settings.sentinel_workspace_id
        self._seed_data = self._load_seed_data(self.settings.mock_data_file)
        logger.info("Sentinel client initialized. mock_mode=%s", self.mock_mode)

    async def query(self, query: str) -> List[Dict[str, Any]]:
        """Run a KQL query and return normalized rows."""

        query_name = get_query_name(query)
        if self.mock_mode:
            return self._run_mock_query(query_name)
        return await self._run_azure_query(query)

    def _load_seed_data(self, seed_file: Path) -> Dict[str, Any]:
        if not seed_file.exists():
            raise FileNotFoundError(f"Mock Sentinel data file not found: {seed_file}")
        with seed_file.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _run_mock_query(self, query_name: str) -> List[Dict[str, Any]]:
        dispatch = {
            "missing_tables": self._mock_missing_tables,
            "stale_ingestion": self._mock_stale_ingestion,
            "connector_health": self._mock_connector_health,
            "orphaned_alerts": self._mock_orphaned_alerts,
            "retention_gap": self._mock_retention_gap,
        }
        handler = dispatch.get(query_name)
        if handler is None:
            raise ValueError(f"Unsupported mock query: {query_name}")
        return handler()

    async def _run_azure_query(self, query: str) -> List[Dict[str, Any]]:
        try:
            from azure.identity.aio import DefaultAzureCredential
            from azure.monitor.query.aio import LogsQueryClient
        except ImportError as exc:
            raise RuntimeError(
                "Azure Monitor Query packages are not installed. Set MOCK_MODE=true or "
                "install azure-monitor-query and azure-identity."
            ) from exc

        credential = DefaultAzureCredential()
        client = LogsQueryClient(credential)
        try:
            response = await client.query_workspace(
                workspace_id=self.settings.sentinel_workspace_id or "",
                query=query,
                timespan=None,
            )
            tables = getattr(response, "tables", []) or []
            rows: List[Dict[str, Any]] = []
            for table in tables:
                columns = [column.name for column in table.columns]
                for row in table.rows:
                    rows.append(dict(zip(columns, row)))
            return rows
        finally:
            await client.close()
            await credential.close()

    def _mock_missing_tables(self) -> List[Dict[str, Any]]:
        present_tables = {
            table["name"]
            for table in self._seed_data["tables"]
            if table.get("last_record")
        }
        missing = sorted(set(self.settings.required_tables) - present_tables)
        return [{"MissingTable": table_name, "GapType": "MISSING_LOG_SOURCE"} for table_name in missing]

    def _mock_stale_ingestion(self) -> List[Dict[str, Any]]:
        now = utc_now()
        rows: List[Dict[str, Any]] = []
        for table in self._seed_data["tables"]:
            if table["name"] not in self.settings.required_tables or not table.get("last_record"):
                continue
            last_record = _parse_timestamp(table["last_record"])
            hours_stale = int((now - last_record).total_seconds() // 3600)
            if hours_stale > self.settings.stale_ingestion_threshold_hours:
                rows.append(
                    {
                        "TableName": table["name"],
                        "HoursStale": hours_stale,
                        "GapType": "STALE_INGESTION",
                    }
                )
        return rows

    def _mock_connector_health(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for connector in self._seed_data["connectors"]:
            if connector["status"].lower() == "success":
                continue
            rows.append(
                {
                    "ResourceName": connector["name"],
                    "ResourceType": connector["type"],
                    "FailureCount": connector["failure_count"],
                    "LastFailure": connector["last_failure"],
                    "GapType": "HEALTH_FAILURE",
                }
            )
        return rows

    def _mock_orphaned_alerts(self) -> List[Dict[str, Any]]:
        incident_alert_ids = {
            alert_id
            for incident in self._seed_data["incidents"]
            for alert_id in incident["alert_ids"]
        }
        grouped: Dict[tuple[str, str], int] = {}
        for alert in self._seed_data["alerts"]:
            if alert["system_alert_id"] in incident_alert_ids:
                continue
            key = (alert["rule_name"], alert["severity"])
            grouped[key] = grouped.get(key, 0) + 1
        return [
            {
                "RuleName": rule_name,
                "Severity": severity,
                "OrphanedCount": count,
                "GapType": "NO_INCIDENTS",
            }
            for (rule_name, severity), count in sorted(grouped.items())
        ]

    def _mock_retention_gap(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        required_days = {
            "SecurityIncident": 365,
            "SigninLogs": 90,
            "SecurityAlert": 90,
        }
        for retention in self._seed_data["retention"]:
            data_type = retention["data_type"]
            if data_type not in required_days:
                continue
            required = required_days[data_type]
            current = retention["days"]
            if current < required:
                rows.append(
                    {
                        "DataType": data_type,
                        "CurrentRetention": current,
                        "RequiredDays": required,
                        "GapType": "RETENTION_GAP",
                    }
                )
        return rows


def utc_now() -> datetime:
    return datetime.now(UTC)
