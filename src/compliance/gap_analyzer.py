"""Deterministic gap detection. No AI scoring or reasoning in this file."""

from __future__ import annotations

import logging
from typing import Dict, List

from src.compliance.policy_evaluator import PolicyEvaluator
from src.config import Settings, get_settings
from src.models import Framework, GapFinding, GapType, RiskLevel
from src.sentinel.client import SentinelClient
from src.sentinel.kql_queries import get_query


logger = logging.getLogger(__name__)


class GapAnalyzer:
    """Aggregate deterministic compliance gaps from telemetry and policy artifacts."""

    TABLE_CONTROL_MAPPING = {
        "SigninLogs": "ISO27001-A.12.4",
        "SecurityEvent": "ISO27001-A.12.4",
        "CommonSecurityLog": "ISO27001-A.12.4",
        "AzureActivity": "ISO27001-A.12.4",
        "SecurityAlert": "NIST-AU-6",
        "SecurityIncident": "HITRUST-10.m",
    }

    def __init__(
        self,
        client: SentinelClient,
        policy_evaluator: PolicyEvaluator | None = None,
        settings: Settings | None = None,
    ):
        self.client = client
        self.settings = settings or get_settings()
        self.policy_evaluator = policy_evaluator or PolicyEvaluator(self.settings)
        self.required_tables = self.settings.required_tables

    async def run_all_checks(self) -> List[GapFinding]:
        findings: List[GapFinding] = []
        findings.extend(await self._check_missing_tables())
        findings.extend(await self._check_stale_ingestion())
        findings.extend(await self._check_connector_health())
        findings.extend(await self._check_orphaned_alerts())
        findings.extend(await self._check_retention())
        findings.extend(self.policy_evaluator.evaluate())
        logger.info("Gap analysis completed. findings=%s", len(findings))
        return findings

    async def _check_missing_tables(self) -> List[GapFinding]:
        query = get_query("missing_tables", {"required_tables_json": self.required_tables})
        results = await self.client.query(query)
        findings = [
            GapFinding(
                control_id=self._map_table_to_control(result["MissingTable"]),
                framework=self._map_control_to_framework(self._map_table_to_control(result["MissingTable"])),
                gap_type=GapType.MISSING_LOG,
                description=f"Required table '{result['MissingTable']}' has no records in the last 7 days.",
                evidence={
                    "table": result["MissingTable"],
                    "query": "missing_tables",
                    "evidence_id": f"TABLE-{result['MissingTable']}",
                },
                risk=RiskLevel.HIGH,
                remediation=f"Enable and validate the data connector that populates {result['MissingTable']}.",
            )
            for result in results
        ]
        return findings

    async def _check_stale_ingestion(self) -> List[GapFinding]:
        query = get_query(
            "stale_ingestion",
            {
                "threshold_hours": self.settings.stale_ingestion_threshold_hours,
                "required_tables_json": self.required_tables,
            },
        )
        results = await self.client.query(query)
        findings = [
            GapFinding(
                control_id=self._map_table_to_control(result["TableName"]),
                framework=self._map_control_to_framework(self._map_table_to_control(result["TableName"])),
                gap_type=GapType.STALE_INGESTION,
                description=f"Table '{result['TableName']}' is stale for {result['HoursStale']} hours.",
                evidence={
                    "table": result["TableName"],
                    "hours_stale": result["HoursStale"],
                    "query": "stale_ingestion",
                    "evidence_id": f"TABLE-{result['TableName']}",
                },
                risk=RiskLevel.HIGH if int(result["HoursStale"]) > 48 else RiskLevel.MEDIUM,
                remediation=f"Investigate the ingestion pipeline or connector configuration for {result['TableName']}.",
            )
            for result in results
        ]
        return findings

    async def _check_connector_health(self) -> List[GapFinding]:
        query = get_query("connector_health")
        results = await self.client.query(query)
        findings = [
            GapFinding(
                control_id="NIST-AU-6",
                framework=Framework.NIST,
                gap_type=GapType.HEALTH_FAILURE,
                description=(
                    f"Sentinel connector '{result['ResourceName']}' reported {result['FailureCount']} failures in the last 7 days."
                ),
                evidence={
                    "resource_name": result["ResourceName"],
                    "resource_type": result["ResourceType"],
                    "failure_count": result["FailureCount"],
                    "last_failure": result["LastFailure"],
                    "query": "connector_health",
                    "evidence_id": f"CONNECTOR-{result['ResourceName']}",
                },
                risk=RiskLevel.HIGH,
                remediation=f"Restore connector health for {result['ResourceName']} and validate end-to-end log ingestion.",
            )
            for result in results
        ]
        return findings

    async def _check_orphaned_alerts(self) -> List[GapFinding]:
        query = get_query("orphaned_alerts")
        results = await self.client.query(query)
        findings = [
            GapFinding(
                control_id="HITRUST-10.m",
                framework=Framework.HITRUST,
                gap_type=GapType.NO_INCIDENTS,
                description=(
                    f"Rule '{result['RuleName']}' has {result['OrphanedCount']} orphaned alerts with no incident linkage."
                ),
                evidence={
                    "rule_name": result["RuleName"],
                    "severity": result["Severity"],
                    "orphaned_count": result["OrphanedCount"],
                    "query": "orphaned_alerts",
                    "evidence_id": f"ALERT-{result['RuleName']}",
                },
                risk=RiskLevel.MEDIUM,
                remediation="Tune automation or analytic rules so qualifying alerts are consistently promoted to incidents.",
            )
            for result in results
        ]
        return findings

    async def _check_retention(self) -> List[GapFinding]:
        query = get_query("retention_gap")
        results = await self.client.query(query)
        findings = [
            GapFinding(
                control_id="ISO27001-A.12.4",
                framework=Framework.ISO27001,
                gap_type=GapType.RETENTION_ISSUE,
                description=(
                    f"Table '{result['DataType']}' retains {result['CurrentRetention']} days; at least {result['RequiredDays']} are required."
                ),
                evidence={
                    "data_type": result["DataType"],
                    "current_retention": result["CurrentRetention"],
                    "required_days": result["RequiredDays"],
                    "query": "retention_gap",
                    "evidence_id": f"RETENTION-{result['DataType']}",
                },
                risk=RiskLevel.MEDIUM,
                remediation="Increase workspace or table retention so audit evidence remains available for the required period.",
            )
            for result in results
        ]
        return findings

    def _map_table_to_control(self, table_name: str) -> str:
        return self.TABLE_CONTROL_MAPPING.get(table_name, "ISO27001-A.12.4")

    def _map_control_to_framework(self, control_id: str) -> Framework:
        if control_id.startswith("HITRUST"):
            return Framework.HITRUST
        if control_id.startswith("NIST"):
            return Framework.NIST
        return Framework.ISO27001

