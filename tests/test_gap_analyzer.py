from src.compliance.gap_analyzer import GapAnalyzer
from src.compliance.policy_evaluator import PolicyEvaluator
from src.config import Settings
from src.models import GapType
from src.sentinel.client import SentinelClient


async def test_gap_analyzer_returns_expected_mock_gaps() -> None:
    settings = Settings()
    analyzer = GapAnalyzer(
        client=SentinelClient(settings),
        policy_evaluator=PolicyEvaluator(settings),
        settings=settings,
    )

    findings = await analyzer.run_all_checks()
    gap_types = {finding.gap_type for finding in findings}

    assert GapType.MISSING_LOG in gap_types
    assert GapType.STALE_INGESTION in gap_types
    assert GapType.HEALTH_FAILURE in gap_types
    assert GapType.NO_INCIDENTS in gap_types
    assert GapType.RETENTION_ISSUE in gap_types
    assert all(finding.control_id != "ISO27001-A.5.1" for finding in findings)

