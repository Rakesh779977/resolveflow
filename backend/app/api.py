from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.agents.workflow import build_resolution_graph
from app.config import get_settings
from app.database import get_db
from app.models import AgentEvent, Case, CaseDocument, DocumentChunk
from app.schemas import ApprovalRequest, CaseCreate
from app.services.document_parser import extract_text, split_into_chunks
from app.services.retrieval import embed_documents

router = APIRouter(prefix="/api")


def _case_or_404(db: Session, case_id: str) -> Case:
    case = db.scalar(
        select(Case).options(selectinload(Case.documents), selectinload(Case.events)).where(Case.id == case_id)
    )
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


def _serialize_case(case: Case) -> dict[str, Any]:
    return {
        "id": case.id, "title": case.title, "category": case.category, "description": case.description,
        "requested_outcome": case.requested_outcome, "status": case.status, "intake": case.intake,
        "research": case.research, "evidence": case.evidence, "plan": case.plan,
        "communication": case.communication, "analysis_mode": case.analysis_mode,
        "approval_status": case.approval_status, "created_at": case.created_at.isoformat(),
        "updated_at": case.updated_at.isoformat(),
        "documents": [{"id": d.id, "filename": d.filename, "content_type": d.content_type, "char_count": d.char_count, "created_at": d.created_at.isoformat()} for d in case.documents],
        "events": [{"id": e.id, "agent": e.agent, "status": e.status, "summary": e.summary, "details": e.details, "created_at": e.created_at.isoformat()} for e in case.events],
    }


@router.get("/health")
def health(db: Session = Depends(get_db)):
    from sqlalchemy import text

    db.execute(text("SELECT 1"))
    settings = get_settings()
    return {"status": "ok", "database": "connected", "mode": settings.resolved_llm_provider}


@router.get("/meta")
def meta():
    settings = get_settings()
    return {"product": "ResolveFlow", "llm_provider": settings.resolved_llm_provider, "embedding_provider": settings.resolved_embedding_provider, "web_research_enabled": bool(settings.tavily_api_key), "demo_mode": settings.resolved_llm_provider == "demo"}


@router.get("/cases")
def list_cases(db: Session = Depends(get_db)):
    cases = db.scalars(select(Case).options(selectinload(Case.documents), selectinload(Case.events)).order_by(desc(Case.updated_at))).all()
    return [_serialize_case(case) for case in cases]


@router.post("/cases", status_code=201)
def create_case(payload: CaseCreate, db: Session = Depends(get_db)):
    case = Case(**payload.model_dump())
    db.add(case)
    db.commit()
    return _serialize_case(_case_or_404(db, case.id))


@router.get("/cases/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db)):
    return _serialize_case(_case_or_404(db, case_id))


@router.post("/cases/{case_id}/documents", status_code=201)
async def upload_document(case_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    case = _case_or_404(db, case_id)
    settings = get_settings()
    raw = await file.read(settings.max_upload_bytes + 1)
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_bytes // (1024 * 1024)} MB limit")
    filename = Path(file.filename or "upload").name
    try:
        text = extract_text(filename, raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not text:
        raise HTTPException(status_code=422, detail="No readable text found in this file")
    chunks = split_into_chunks(text)
    embeddings = embed_documents(chunks)
    document = CaseDocument(case_id=case.id, filename=filename, content_type=file.content_type or "application/octet-stream", extracted_text=text, char_count=len(text))
    db.add(document)
    db.flush()
    for index, chunk in enumerate(chunks):
        db.add(DocumentChunk(document_id=document.id, case_id=case.id, chunk_index=index, text=chunk, embedding=embeddings[index], metadata_json={"filename": filename}))
    db.add(AgentEvent(case_id=case.id, agent="Document Ingestion", status="completed", summary=f"Extracted {len(text):,} characters and indexed {len(chunks)} chunks from {filename}.", details={"filename": filename, "chunks": len(chunks), "embedding_mode": get_settings().resolved_embedding_provider}))
    case.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"document": {"id": document.id, "filename": filename, "char_count": len(text), "chunks": len(chunks)}}


@router.post("/cases/{case_id}/analyze")
async def analyze_case(case_id: str, db: Session = Depends(get_db)):
    case = _case_or_404(db, case_id)
    if case.status == "analyzing":
        raise HTTPException(status_code=409, detail="Analysis is already running")
    case.status = "analyzing"
    db.commit()
    try:
        workflow = build_resolution_graph()
        result = await workflow.ainvoke({
            "case_id": case.id, "title": case.title, "category": case.category,
            "description": case.description, "requested_outcome": case.requested_outcome,
            "documents": [{"id": d.id, "filename": d.filename} for d in case.documents], "events": [],
        })
        case.intake = result.get("intake", {})
        case.research = result.get("research", {})
        case.evidence = result.get("evidence", {})
        case.plan = result.get("plan", {})
        case.communication = result.get("communication", {})
        case.analysis_mode = result.get("mode", "demo")
        case.status = "awaiting_approval"
        case.approval_status = "pending"
        for event in result.get("events", []):
            db.add(AgentEvent(case_id=case.id, agent=event["agent"], status=event.get("status", "completed"), summary=event.get("summary", ""), details=event.get("details", {})))
        db.commit()
        db.expire_all()
    except Exception as exc:
        case.status = "analysis_failed"
        db.commit()
        raise HTTPException(status_code=500, detail=f"Analysis failed: {type(exc).__name__}. Check backend logs.") from exc
    return _serialize_case(_case_or_404(db, case.id))


@router.post("/cases/{case_id}/approval")
def update_approval(case_id: str, payload: ApprovalRequest, db: Session = Depends(get_db)):
    case = _case_or_404(db, case_id)
    if not case.communication.get("body"):
        raise HTTPException(status_code=409, detail="Run analysis and generate a draft before reviewing it")
    if payload.decision == "approve":
        case.approval_status = "approved_by_user"
        case.status = "approved"
        summary = "User approved the draft. No email was sent by ResolveFlow."
    elif payload.decision == "request_changes":
        case.approval_status = "changes_requested"
        case.status = "needs_revision"
        summary = "User requested changes to the proposed resolution."
    else:
        case.approval_status = "rejected"
        case.status = "closed"
        summary = "User rejected the proposed communication."
    db.add(AgentEvent(case_id=case.id, agent="Human Review", status=payload.decision, summary=summary, details={"note": payload.note, "decision": payload.decision}))
    db.commit()
    db.expire_all()
    return _serialize_case(_case_or_404(db, case.id))


@router.post("/demo/seed", status_code=201)
def create_demo_case(db: Session = Depends(get_db)):
    existing = db.scalar(select(Case).where(Case.title == "Delivery marked complete, but parcel never arrived"))
    if existing:
        return _serialize_case(_case_or_404(db, existing.id))
    case = Case(
        title="Delivery marked complete, but parcel never arrived",
        category="delivery",
        description="My order is marked as delivered in the shopping app, but I did not receive the parcel. I checked with the reception desk and immediate neighbours, and nobody has accepted it. I want the seller to investigate and either deliver the item or provide a refund if the parcel cannot be located.",
        requested_outcome="Locate and deliver the parcel, or issue a refund if it is lost.",
        status="draft",
    )
    db.add(case)
    db.flush()
    sample_text = """ORDER CONFIRMATION\nMerchant: Northstar Home\nOrder reference: NSH-48291\nOrder date: 12 December 2026\nItem: Wireless desk lamp\nTotal paid: INR 2,499\n\nDELIVERY STATUS SCREENSHOT\nOrder reference: NSH-48291\nStatus: Delivered\nDelivery date: 18 December 2026\nProof of delivery: Not available in the screenshot\n\nCUSTOMER NOTE\nThe customer reports that the parcel was not received. Reception desk and nearby neighbours were checked. No recipient was identified."""
    document = CaseDocument(case_id=case.id, filename="sample-order-and-delivery-evidence.txt", content_type="text/plain", extracted_text=sample_text, char_count=len(sample_text))
    db.add(document)
    db.flush()
    chunks = split_into_chunks(sample_text)
    embeddings = embed_documents(chunks)
    for index, chunk in enumerate(chunks):
        db.add(DocumentChunk(document_id=document.id, case_id=case.id, chunk_index=index, text=chunk, embedding=embeddings[index], metadata_json={"filename": document.filename}))
    db.add(AgentEvent(case_id=case.id, agent="Demo Setup", status="completed", summary="Created a sample delivery dispute with an example order and delivery record.", details={"demo": True}))
    db.commit()
    return _serialize_case(_case_or_404(db, case.id))
