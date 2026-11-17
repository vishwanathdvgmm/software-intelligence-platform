"""Evaluation Dataset parser and structures."""

import json
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import List, Optional, Dict, Any, Union
from uuid import UUID

from pydantic import Field

from sip.core.contracts.base import SIPBaseModel, new_uuid, utc_now
from sip.core.contracts.knowledge import AuthorityLevel

class EvaluationDomain(StrEnum):
    """The domain or subsystem being evaluated."""
    RETRIEVAL = "retrieval"
    RAG = "rag"
    EXPERT = "expert"
    AGENT = "agent"
    END_TO_END = "e2e"

class EvaluationCase(SIPBaseModel):
    """A stable identity for an individual evaluation case within a dataset."""
    id: UUID = Field(default_factory=new_uuid)
    stable_identifier: str = Field(..., description="Stable human-readable identifier for the case")
    
    # Core inputs
    input_query: str | None = None
    input_context: dict[str, Any] | None = None
    expert_id: UUID | None = None
    
    # Expected references where applicable
    expected_answer: str | None = None
    expected_sources: List[str] = Field(default_factory=list)
    expected_tools: List[str] = Field(default_factory=list)
    expected_state: str | None = None
    
    # Case metadata
    metadata: dict[str, Any] = Field(default_factory=dict)

class EvaluationDataset(SIPBaseModel):
    """Immutable evaluation dataset."""
    id: UUID = Field(default_factory=new_uuid)
    stable_dataset_id: str
    version: str
    domain: EvaluationDomain
    
    name: str
    description: str = ""
    
    cases: List[EvaluationCase] = Field(default_factory=list)
    
    created_at: datetime = Field(default_factory=utc_now)
    provenance: str = ""
    
    @classmethod
    def load_from_file(cls, path: str | Path, stable_id: str, version: str, domain: EvaluationDomain) -> "EvaluationDataset":
        """Load an evaluation dataset from a JSON file."""
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        cases = []
        for i, item in enumerate(data):
            # Parse traditional format into new format
            q_id = item.get("id", f"case-{i}")
            cases.append(
                EvaluationCase(
                    stable_identifier=q_id,
                    input_query=item.get("question"),
                    expected_answer=item.get("expected_answer"),
                    expected_sources=item.get("expected_sources", []),
                    metadata={"difficulty": item.get("difficulty", "Medium")}
                )
            )
            
        return cls(
            stable_dataset_id=stable_id,
            version=version,
            domain=domain,
            name=f"{stable_id} v{version}",
            cases=cases
        )

