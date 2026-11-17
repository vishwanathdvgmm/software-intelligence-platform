"""Tests for the M8 Evaluation subsystem."""

import pytest
from typing import Dict, Any

from sip.core.contracts.output import EvaluationResult, MetricValue, EvaluationSystem
from sip.evaluation.dataset import EvaluationDataset, EvaluationCase, EvaluationDomain
from sip.evaluation.metrics import MetricEngine, MetricStatus
from sip.evaluation.regression import RegressionAnalyzer, Baseline, RegressionStatus
from sip.evaluation.runner import EvaluationRunner

def test_dataset_immutability_and_structure() -> None:
    """Test dataset versioning and immutability structures."""
    dataset = EvaluationDataset(
        stable_dataset_id="test_ds",
        version="v1.0",
        domain=EvaluationDomain.RETRIEVAL,
        name="Test Dataset",
        cases=[
            EvaluationCase(
                stable_identifier="case-1",
                input_query="What is SIP?",
                expected_sources=["doc_1", "doc_2"]
            )
        ]
    )
    
    assert dataset.stable_dataset_id == "test_ds"
    assert dataset.version == "v1.0"
    assert len(dataset.cases) == 1
    assert dataset.cases[0].stable_identifier == "case-1"

def test_metric_engine_unknown_na_handling() -> None:
    """Test that MetricEngine handles missing expected data without defaulting to zero."""
    # If no expected sources are provided, precision/recall should be None (N/A)
    retrieved = ["doc_1", "doc_2"]
    expected: list[str] = []
    
    precision = MetricEngine.calculate_precision_at_k(retrieved, expected, 5)
    recall = MetricEngine.calculate_recall_at_k(retrieved, expected, 5)
    
    assert precision is None
    assert recall is None
    
    metrics = MetricEngine.evaluate_retrieval(retrieved, expected, 5)
    # Shouldn't contain precision or recall
    assert "precision_at_k" not in metrics
    assert "recall_at_k" not in metrics

def test_metric_engine_calculations() -> None:
    retrieved = ["doc_1", "doc_2", "doc_3", "doc_4"]
    expected = ["doc_2", "doc_4", "doc_5"]
    
    metrics = MetricEngine.evaluate_retrieval(retrieved, expected, k=2)
    # top 2 are doc_1, doc_2. Expected has doc_2. Precision@2 = 1/2 = 0.5
    assert metrics["precision_at_k"] is not None
    assert metrics["precision_at_k"].value == 0.5
    
    # Recall@2 = 1 / 3 = 0.333
    assert metrics["recall_at_k"] is not None
    assert abs(metrics["recall_at_k"].value - 0.333) < 0.01

@pytest.mark.asyncio
async def test_evaluation_runner() -> None:
    dataset = EvaluationDataset(
        stable_dataset_id="test_ds",
        version="v1.0",
        domain=EvaluationDomain.RAG,
        name="Test Dataset",
        cases=[
            EvaluationCase(
                stable_identifier="case-1",
                input_query="What is SIP?",
                expected_sources=["doc_1"],
                expected_answer="Software Intelligence Platform"
            )
        ]
    )
    
    async def mock_system(case: EvaluationCase) -> Dict[str, Any]:
        return {
            "retrieved_sources": ["doc_1", "doc_2"],
            "answer": "It is a Software Intelligence Platform"
        }
        
    runner = EvaluationRunner(system_adapter=mock_system)
    results = await runner.evaluate_dataset(dataset, system=EvaluationSystem.SIP)
    
    assert len(results) == 1
    res = results[0]
    
    assert res.dataset_name == "Test Dataset"
    assert "case_id:case-1" in res.notes
    
    assert res.precision_at_k is not None
    assert res.precision_at_k.value == 0.2  # 1/5 since k=5 default
    
    assert res.recall_at_k is not None
    assert res.recall_at_k.value == 1.0
    
    assert res.groundedness is not None
    assert res.groundedness.value == 1.0

def test_regression_analyzer() -> None:
    # Baseline
    base_res = EvaluationResult(
        experiment_id="base",
        system=EvaluationSystem.BASELINE,
        dataset_name="DS1",
        precision_at_k=MetricValue(name="Precision@5", value=0.8, higher_is_better=True)
    )
    baseline = Baseline(
        version="1.0",
        system_version="1.0",
        dataset_version="1.0",
        metric_version="1.0",
        results=[base_res]
    )
    
    # Test runs
    test_res_no_change = EvaluationResult(
        experiment_id="test1",
        system=EvaluationSystem.SIP,
        dataset_name="DS1",
        precision_at_k=MetricValue(name="Precision@5", value=0.82, higher_is_better=True) # within 0.05 tolerance
    )
    
    test_res_regression = EvaluationResult(
        experiment_id="test2",
        system=EvaluationSystem.SIP,
        dataset_name="DS1",
        precision_at_k=MetricValue(name="Precision@5", value=0.7, higher_is_better=True) # dropped more than 0.05
    )
    
    test_res_improvement = EvaluationResult(
        experiment_id="test3",
        system=EvaluationSystem.SIP,
        dataset_name="DS1",
        precision_at_k=MetricValue(name="Precision@5", value=0.9, higher_is_better=True) # improved more than 0.05
    )
    
    res1 = RegressionAnalyzer.compare(baseline, [test_res_no_change], tolerance=0.05)
    assert res1[0].status == RegressionStatus.NO_CHANGE
    
    res2 = RegressionAnalyzer.compare(baseline, [test_res_regression], tolerance=0.05)
    assert res2[0].status == RegressionStatus.REGRESSION
    
    res3 = RegressionAnalyzer.compare(baseline, [test_res_improvement], tolerance=0.05)
    assert res3[0].status == RegressionStatus.IMPROVEMENT

