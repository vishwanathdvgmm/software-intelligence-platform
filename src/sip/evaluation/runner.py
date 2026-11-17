"""Evaluation Runner for SIP.

Coordinates the evaluation of a dataset across different domains.
"""
import time
from typing import List, Dict, Optional, Any, Callable, Awaitable
from uuid import UUID

from sip.core.contracts import EvaluationResult, EvaluationSystem, MetricValue
from sip.evaluation.dataset import EvaluationDataset, EvaluationCase, EvaluationDomain
from sip.evaluation.metrics import MetricEngine

class EvaluationRunner:
    """Boundary for executing evaluation cases and calculating metrics."""
    
    def __init__(self, system_adapter: Callable[[EvaluationCase], Awaitable[Dict[str, Any]]]) -> None:
        """
        Initialize the runner with a system adapter.
        
        The system adapter is a function that takes an EvaluationCase and returns a dictionary 
        of results (e.g., 'retrieved_sources', 'answer', 'tool_calls') from the System Under Test.
        """
        self.system_adapter = system_adapter
        
    async def evaluate_dataset(
        self, 
        dataset: EvaluationDataset, 
        system: EvaluationSystem = EvaluationSystem.SIP,
        experiment_id: str = "exp_01"
    ) -> List[EvaluationResult]:
        """Execute a dataset and return evaluation results."""
        
        results: List[EvaluationResult] = []
        for case in dataset.cases:
            start_time = time.time()
            
            try:
                # 1. Execute system
                system_output = await self.system_adapter(case)
                latency = (time.time() - start_time) * 1000
                
                # Metrics tracking
                metrics: Dict[str, Any] = {}
                
                # 2. Domain-specific metrics
                if dataset.domain in [EvaluationDomain.RETRIEVAL, EvaluationDomain.RAG, EvaluationDomain.END_TO_END]:
                    retrieved = system_output.get("retrieved_sources", [])
                    retrieval_metrics = MetricEngine.evaluate_retrieval(
                        retrieved=retrieved,
                        expected=case.expected_sources
                    )
                    
                    if "precision_at_k" in retrieval_metrics:
                        metrics["precision_at_k"] = retrieval_metrics["precision_at_k"]
                    if "recall_at_k" in retrieval_metrics:
                        metrics["recall_at_k"] = retrieval_metrics["recall_at_k"]
                    if "hit_rate_at_k" in retrieval_metrics:
                        metrics["hit_rate_at_k"] = retrieval_metrics["hit_rate_at_k"]
                    if "mrr" in retrieval_metrics:
                        metrics["mrr"] = retrieval_metrics["mrr"]
                        
                if dataset.domain in [EvaluationDomain.RAG, EvaluationDomain.AGENT, EvaluationDomain.END_TO_END]:
                    answer = system_output.get("answer", "")
                    gen_metrics = MetricEngine.evaluate_llm_generation(answer, case.expected_answer or "")
                    if "groundedness" in gen_metrics:
                        metrics["groundedness"] = gen_metrics["groundedness"]
                
                # 3. Agent / Expert specific (Stubbed in system output validation)
                if dataset.domain in [EvaluationDomain.EXPERT, EvaluationDomain.AGENT]:
                    tool_calls = system_output.get("tool_calls", [])
                    if case.expected_tools:
                        tool_hit = sum(1 for t in tool_calls if t in case.expected_tools)
                        metrics["faithfulness"] = MetricValue(
                            name="ToolAdherence", 
                            value=tool_hit / len(case.expected_tools), 
                            threshold=1.0
                        )
                
                result = EvaluationResult(
                    experiment_id=experiment_id,
                    system=system,
                    dataset_name=dataset.name,
                    mean_latency_ms=latency,
                    notes=f"case_id:{case.stable_identifier}",
                    **metrics
                )
                
                results.append(result)
                
            except Exception as e:
                # Capture failed executions explicitly
                results.append(EvaluationResult(
                    experiment_id=experiment_id,
                    system=system,
                    dataset_name=dataset.name,
                    notes=f"case_id:{case.stable_identifier} ERROR:{str(e)}"
                ))

        return results
