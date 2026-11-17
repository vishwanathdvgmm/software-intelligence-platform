"""Baseline and Regression Management for Evaluation."""

from enum import StrEnum
from typing import List, Dict, Optional, Any
from uuid import UUID

from pydantic import Field

from sip.core.contracts.base import SIPBaseModel, new_uuid, utc_now
from sip.core.contracts.output import EvaluationResult

class RegressionStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    REGRESSION = "REGRESSION"
    IMPROVEMENT = "IMPROVEMENT"
    NO_CHANGE = "NO_CHANGE"
    INCONCLUSIVE = "INCONCLUSIVE"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"

class Baseline(SIPBaseModel):
    """Explicit representation of a baseline for comparison."""
    id: UUID = Field(default_factory=new_uuid)
    version: str
    system_version: str
    dataset_version: str
    metric_version: str
    execution_conditions: dict[str, Any] = Field(default_factory=dict)
    
    results: List[EvaluationResult] = Field(default_factory=list)

class RegressionResult(SIPBaseModel):
    """Result of a comparison between a baseline and a test run."""
    case_id: UUID | None = None
    metric_name: str
    baseline_value: float | None = None
    test_value: float | None = None
    status: RegressionStatus
    tolerance: float = 0.05
    
class RegressionAnalyzer:
    """Analyzes differences between two evaluation runs."""
    
    @staticmethod
    def _compare_metric(baseline_val: float | None, test_val: float | None, higher_is_better: bool, tolerance: float) -> RegressionStatus:
        if baseline_val is None and test_val is None:
            return RegressionStatus.NOT_APPLICABLE
        if baseline_val is None or test_val is None:
            return RegressionStatus.INCONCLUSIVE
            
        diff = test_val - baseline_val
        
        if abs(diff) <= tolerance:
            return RegressionStatus.NO_CHANGE
            
        if higher_is_better:
            return RegressionStatus.IMPROVEMENT if diff > 0 else RegressionStatus.REGRESSION
        else:
            return RegressionStatus.IMPROVEMENT if diff < 0 else RegressionStatus.REGRESSION

    @classmethod
    def compare(cls, baseline: Baseline, test_results: List[EvaluationResult], tolerance: float = 0.05) -> List[RegressionResult]:
        """Compare a list of test results against a baseline."""
        
        baseline_map = {res.id: res for res in baseline.results} # In a real system, we map by case_id/dataset_name
        
        # MOCK: For this MVP, we map by dataset name since case identity tracking across full E2E needs case_id threading
        # We will iterate through test results and find matching baselines
        
        comparisons = []
        for test_res in test_results:
            base_res = next((r for r in baseline.results if r.dataset_name == test_res.dataset_name), None)
            
            if not base_res:
                comparisons.append(RegressionResult(
                    metric_name="all",
                    status=RegressionStatus.UNKNOWN
                ))
                continue
                
            # Compare available metrics
            if test_res.precision_at_k and base_res.precision_at_k:
                status = cls._compare_metric(
                    base_res.precision_at_k.value, 
                    test_res.precision_at_k.value,
                    test_res.precision_at_k.higher_is_better,
                    tolerance
                )
                comparisons.append(RegressionResult(
                    metric_name=test_res.precision_at_k.name,
                    baseline_value=base_res.precision_at_k.value,
                    test_value=test_res.precision_at_k.value,
                    status=status
                ))
                
            if test_res.recall_at_k and base_res.recall_at_k:
                status = cls._compare_metric(
                    base_res.recall_at_k.value, 
                    test_res.recall_at_k.value,
                    test_res.recall_at_k.higher_is_better,
                    tolerance
                )
                comparisons.append(RegressionResult(
                    metric_name=test_res.recall_at_k.name,
                    baseline_value=base_res.recall_at_k.value,
                    test_value=test_res.recall_at_k.value,
                    status=status
                ))
                
        return comparisons
