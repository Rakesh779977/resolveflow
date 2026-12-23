from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Confidence = Literal["high", "medium", "low", "insufficient"]


class IntakeOutput(BaseModel):
    category: str = "other"
    entity: str | None = None
    reference_id: str | None = None
    dates: list[str] = Field(default_factory=list)
    amount: str | None = None
    currency: str | None = None
    issue_summary: str
    requested_outcome: str = ""
    missing_information: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    confidence: Confidence = "low"
    confidence_reason: str = ""


class EvidenceFact(BaseModel):
    claim: str
    source: str
    excerpt: str
    page: int | None = None
    kind: Literal["user_provided", "document", "research", "inference"] = "document"


class DocumentOutput(BaseModel):
    summary: str
    facts: list[EvidenceFact] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ResearchFinding(BaseModel):
    claim: str
    source_title: str = ""
    url: str = ""
    excerpt: str = ""
    retrieved_at: str = ""
    confidence: Confidence = "low"
    source_classification: str = "unclassified"


class ResearchOutput(BaseModel):
    research_status: str = "not_configured"
    findings: list[ResearchFinding] = Field(default_factory=list)
    recommended_policy_checks: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    sources_are_live: bool = False


class EvidenceOutput(BaseModel):
    evidence_score: int = Field(ge=0, le=100)
    confidence: Confidence = "insufficient"
    confidence_reason: str = ""
    verified_facts: list[str] = Field(default_factory=list)
    supported_claims: list[str] = Field(default_factory=list)
    unverified_claims: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    readiness: Literal["ready", "needs_information", "weak", "conflicting"] = "needs_information"
    rationale: str
    recommended_next_steps: list[str] = Field(default_factory=list)


class PlanStep(BaseModel):
    title: str
    description: str
    priority: Literal["low", "medium", "high"] = "medium"


class PlanOutput(BaseModel):
    objective: str
    strategy: str
    why_selected: str = ""
    steps: list[PlanStep] = Field(default_factory=list)
    escalation_path: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    information_still_required: list[str] = Field(default_factory=list)


class CommunicationOutput(BaseModel):
    subject: str
    body: str
    tone: str = "polite and factual"
    placeholders: list[str] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


class FollowUpOutput(BaseModel):
    status_assessment: str
    pending_actions: list[str] = Field(default_factory=list)
    reminders: list[str] = Field(default_factory=list)
    resolved: bool = False
    notes: str = ""


OUTPUT_SCHEMAS = {
    "intake": IntakeOutput,
    "document": DocumentOutput,
    "research": ResearchOutput,
    "evidence": EvidenceOutput,
    "planner": PlanOutput,
    "communication": CommunicationOutput,
    "followup": FollowUpOutput,
}
