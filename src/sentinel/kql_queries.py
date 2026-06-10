"""KQL queries as Python constants."""

from __future__ import annotations

import json
from typing import Any, Dict


KQL_MISSING_TABLES = """
// query_name:missing_tables
let required_tables = dynamic({required_tables_json});
let present_tables = union withsource=TableName *
| where TimeGenerated > ago(7d)
| summarize by TableName;
required_tables
| mv-expand RequiredTable = required_tables
| where RequiredTable !in (present_tables | project TableName)
| project MissingTable = tostring(RequiredTable), GapType = "MISSING_LOG_SOURCE"
"""

KQL_STALE_INGESTION = """
// query_name:stale_ingestion
let threshold_hours = {threshold_hours};
let required_tables = dynamic({required_tables_json});
union withsource=TableName *
| where TableName in (required_tables)
| summarize LastRecord = max(TimeGenerated) by TableName
| extend HoursStale = datetime_diff('hour', now(), LastRecord)
| where HoursStale > threshold_hours
| project TableName, HoursStale, GapType = "STALE_INGESTION"
"""

KQL_CONNECTOR_HEALTH = """
// query_name:connector_health
SentinelHealth
| where TimeGenerated > ago(7d)
| where Status != "Success"
| summarize FailureCount = count(), LastFailure = max(TimeGenerated) by ResourceName, ResourceType
| project ResourceName, ResourceType, FailureCount, LastFailure, GapType = "HEALTH_FAILURE"
"""

KQL_ORPHANED_ALERTS = """
// query_name:orphaned_alerts
SecurityAlert
| where TimeGenerated > ago(14d)
| where SystemAlertId !in (
    SecurityIncident
    | mv-expand AlertIds
    | project AlertIds
)
| summarize OrphanedCount = count() by RuleName, Severity
| where OrphanedCount > 0
| project RuleName, Severity, OrphanedCount, GapType = "NO_INCIDENTS"
"""

KQL_RETENTION_GAP = """
// query_name:retention_gap
Usage
| where TimeGenerated > ago(30d)
| summarize CurrentRetention = max(RetentionPeriodInDays) by DataType
| where DataType in ("SecurityIncident", "SigninLogs", "SecurityAlert")
| extend RequiredDays = case(
    DataType == "SecurityIncident", 365,
    DataType == "SigninLogs", 90,
    90
)
| where CurrentRetention < RequiredDays
| project DataType, CurrentRetention, RequiredDays, GapType = "RETENTION_GAP"
"""

ALL_QUERIES = {
    "missing_tables": KQL_MISSING_TABLES,
    "stale_ingestion": KQL_STALE_INGESTION,
    "connector_health": KQL_CONNECTOR_HEALTH,
    "orphaned_alerts": KQL_ORPHANED_ALERTS,
    "retention_gap": KQL_RETENTION_GAP,
}


def get_query(query_name: str, params: Dict[str, Any] | None = None) -> str:
    """Return a formatted query string."""

    if query_name not in ALL_QUERIES:
        raise KeyError(f"Unknown KQL query: {query_name}")

    params = params or {}
    normalized: Dict[str, Any] = {}
    for key, value in params.items():
        if isinstance(value, (list, tuple, dict)):
            normalized[key] = json.dumps(value)
        else:
            normalized[key] = value
    return ALL_QUERIES[query_name].format(**normalized)


def get_query_name(query: str) -> str:
    """Extract the embedded query name comment from a KQL string."""

    for line in query.splitlines():
        cleaned = line.strip()
        if cleaned.startswith("// query_name:"):
            return cleaned.split(":", 1)[1].strip()
    raise ValueError("KQL query name marker was not found")

