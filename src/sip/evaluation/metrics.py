"""Evaluation Metrics calculation engine.

Calculates Retrieval, Context, and Generation metrics. Explicitly handles
NA, UNKNOWN outcomes without defaulting to zero.
"""

from typing import List, Dict, Any, Optional

from sip.core.contracts import MetricValue

class MetricStatus:
    """Status of a metric evaluation."""
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"

class MetricEngine:
    
    @staticmethod
    def calculate_precision_at_k(retrieved_sources: List[str], expected_sources: List[str], k: int) -> Optional[float]:
        """Precision@K = Relevant Retrieved Results / K
        
        Returns None if not applicable (e.g. expected sources empty and we don't have enough data)
        """
        if k <= 0:
            return None
            
        if not expected_sources:
            return None
        
        top_k = retrieved_sources[:k]
        relevant_retrieved = sum(1 for source in top_k if source in expected_sources)
        return relevant_retrieved / k

    @staticmethod
    def calculate_recall_at_k(retrieved_sources: List[str], expected_sources: List[str], k: int) -> Optional[float]:
        """Recall@K = Relevant Retrieved Results / Total Relevant Results"""
        if not expected_sources:
            return None
        
        top_k = retrieved_sources[:k]
        relevant_retrieved = sum(1 for source in top_k if source in expected_sources)
        return relevant_retrieved / len(expected_sources)

    @staticmethod
    def calculate_hit_rate_at_k(retrieved_sources: List[str], expected_sources: List[str], k: int) -> Optional[float]:
        """Hit@K = 1 if at least one relevant result exists, 0 otherwise"""
        if not expected_sources:
            return None
            
        top_k = retrieved_sources[:k]
        for source in top_k:
            if source in expected_sources:
                return 1.0
        return 0.0
        
    @staticmethod
    def calculate_mrr(retrieved_sources: List[str], expected_sources: List[str]) -> Optional[float]:
        """Mean Reciprocal Rank"""
        if not expected_sources:
            return None
            
        for i, source in enumerate(retrieved_sources):
            if source in expected_sources:
                return 1.0 / (i + 1)
        return 0.0

    @classmethod
    def evaluate_retrieval(cls, retrieved: List[str], expected: List[str], k: int = 5) -> Dict[str, MetricValue]:
        """Evaluate retrieval performance and return available metrics."""
        
        precision = cls.calculate_precision_at_k(retrieved, expected, k)
        recall = cls.calculate_recall_at_k(retrieved, expected, k)
        hit_rate = cls.calculate_hit_rate_at_k(retrieved, expected, k)
        mrr = cls.calculate_mrr(retrieved, expected)
        
        metrics = {}
        if precision is not None:
            metrics["precision_at_k"] = MetricValue(name=f"Precision@{k}", value=precision, threshold=0.6)
        if recall is not None:
            metrics["recall_at_k"] = MetricValue(name=f"Recall@{k}", value=recall, threshold=0.7)
        if hit_rate is not None:
            metrics["hit_rate_at_k"] = MetricValue(name=f"Hit Rate@{k}", value=hit_rate, threshold=1.0)
        if mrr is not None:
            metrics["mrr"] = MetricValue(name="MRR", value=mrr, threshold=0.5)
            
        return metrics

    @classmethod
    def evaluate_llm_generation(cls, answer: str, expected: str) -> Dict[str, MetricValue]:
        """Evaluate LLM behavior, such as answer alignment."""
        if not expected:
            return {}
            
        # Basic heuristic for answer inclusion (for MVP/Baseline). 
        # Advanced implementations would use an LLM as a judge.
        is_aligned = expected.lower() in answer.lower()
        
        return {
            "groundedness": MetricValue(name="Groundedness", value=1.0 if is_aligned else 0.0, threshold=1.0)
        }
