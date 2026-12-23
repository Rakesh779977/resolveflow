from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CaseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=220)
    category: str = Field(default="other", max_length=80)
    description: str = Field(min_length=10, max_length=20_000)
    requested_outcome: str = Field(default="", max_length=4_000)


class ApprovalRequest(BaseModel):
    decision: Literal["approve", "request_changes", "reject"]
    note: str = Field(default="", max_length=2_000)


class DocumentOut(BaseModel):
    id: str
    filename: str
    content_type: str
    char_count: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class EventOut(BaseModel):
    id: str
    agent: str
    status: str
    summary: str
    details: dict[str, Any]
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class CaseOut(BaseModel):
    id: str
    title: str
    category: str
    description: str
    requested_outcome: str
    status: str
    intake: dict[str, Any]
    research: dict[str, Any]
    evidence: dict[str, Any]
    plan: dict[str, Any]
    communication: dict[str, Any]
    analysis_mode: str
    approval_status: str
    created_at: datetime
    updated_at: datetime
    documents: list[DocumentOut] = []
    events: list[EventOut] = []
    model_config = ConfigDict(from_attributes=True)


class HealthOut(BaseModel):
    status: str
    database: str
    mode: str
