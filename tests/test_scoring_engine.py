from src.compliance.gap_analyzer import GapAnalyzer
from src.compliance.policy_evaluator import PolicyEvaluator
from src.compliance.scoring_engine import ScoringEngine
from src.config import Settings
from src.sentinel.client import SentinelClient


async def test_scoring_engine_scores_logging_lower_than_policy_control() -> None:
    settings = Settings()
    analyzer = GapAnalyzer(
        client=SentinelClient(settings),
        policy_evaluator=PolicyEvaluator(settings),
        settings=settings,
    )
    findings = await analyzer.run_all_checks()

    engine = ScoringEngine(settings)
    scores = engine.calculate_scores(findings)
    score_lookup = {score.control_id: score for score in scores}

    assert score_lookup["ISO27001-A.12.4"].score < 100
    assert score_lookup["ISO27001-A.5.1"].score == 100
    assert score_lookup["ISO27001-A.5.1"].maturity.value == "audit_ready"

