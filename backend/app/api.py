from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from langgraph.types import Command
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.agents.workflow import get_compiled_graph
from app.config import get_settings
from app.database import get_db
from app.models import AgentEvent, Case, CaseDocument, DocumentChunk, User
from app.schemas import ApprovalRequest, CaseCreate
from app.services.document_parser import extract_text, split_into_chunks
from app.services.retrieval import embed_documents

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
LOCAL_USER_EMAIL = "local-demo@resolveflow.local"


def _workspace_user(db: Session) -> User:
    """Provide an isolated local workspace; never silently enable anonymous production access."""
    if get_settings().environment == "production":
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured. The local workspace is disabled in production.",
        )
    user = db.scalar(select(User).where(User.email == LOCAL_USER_EMAIL))
    if user is None:
        user = User(
            email=LOCAL_USER_EMAIL,
            name="Local Demo User",
            password_hash="!local-workspace-no-login!",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def _case_or_404(db: Session, case_id: str, user_id: str) -> Case:
    case = db.scalar(
        select(Case)
        .options(selectinload(Case.documents), selectinload(Case.events))
        .where(Case.id == case_id, Case.user_id == user_id)
    )
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


def _serialize_case(case: Case) -> dict[str, Any]:
    return {
        "id": case.id,
        "title": case.title,
        "category": case.category,
        "description": case.description,
        "requested_outcome": case.requested_outcome,
        "status": case.status,
        "intake": case.intake,
        "research": case.research,
        "evidence": case.evidence,
        "plan": case.plan,
        "communication": case.communication,
        "follow_up": case.follow_up,
        "summary": case.summary,
        "analysis_mode": case.analysis_mode,
        "approval_status": case.approval_status,
        "created_at": case.created_at.isoformat(),
        "updated_at": case.updated_at.isoformat(),
        "documents": [
            {
                "id": document.id,
                "filename": document.filename,
                "content_type": document.content_type,
                "char_count": document.char_count,
                "created_at": document.created_at.isoformat(),
            }
            for document in case.documents
        ],
        "events": [
            {
                "id": event.id,
                "agent": event.agent,
                "status": event.status,
                "summary": event.summary,
                "details": event.details,
                "created_at": event.created_at.isoformat(),
            }
            for event in case.events
        ],
    }


def _persist_graph_result(db: Session, case: Case, result: dict[str, Any], user_id: str) -> None:
    for field in (
        "intake",
        "research",
        "evidence",
        "plan",
        "communication",
        "follow_up",
        "summary",
        "token_usage",
    ):
        if field in result:
            setattr(case, field, result[field])
    case.analysis_mode = result.get("mode", case.analysis_mode or "demo")
    known = {
        (event.agent, event.summary, event.status)
        for event in case.events
    }
    for event in result.get("events", []):
        signature = (
            event.get("agent", ""),
            event.get("summary", ""),
            event.get("status", "completed"),
        )
        if signature in known:
            continue
        db.add(
            AgentEvent(
                case_id=case.id,
                user_id=user_id,
                agent=signature[0],
                status=signature[2],
                summary=signature[1],
                details=event.get("details", {}),
            )
        )
        known.add(signature)
    case.updated_at = datetime.now(timezone.utc)


@router.get("/health")
def health(db: Session = Depends(get_db)):
    from sqlalchemy import text

    db.execute(text("SELECT 1"))
    settings = get_settings()
    return {"status": "ok", "database": "connected", "mode": settings.resolved_llm_provider}


@router.get("/meta")
def meta():
    settings = get_settings()
    return {
        "product": "ResolveFlow",
        "llm_provider": settings.resolved_llm_provider,
        "embedding_provider": settings.resolved_embedding_provider,
        "web_research_enabled": bool(settings.tavily_api_key),
        "demo_mode": settings.resolved_llm_provider == "demo",
    }


@router.get("/cases")
def list_cases(db: Session = Depends(get_db)):
    user = _workspace_user(db)
    cases = db.scalars(
        select(Case)
        .options(selectinload(Case.documents), selectinload(Case.events))
        .where(Case.user_id == user.id)
        .order_by(desc(Case.updated_at))
    ).all()
    return [_serialize_case(case) for case in cases]


@router.post("/cases", status_code=201)
def create_case(payload: CaseCreate, db: Session = Depends(get_db)):
    user = _workspace_user(db)
    case = Case(user_id=user.id, **payload.model_dump())
    db.add(case)
    db.commit()
    return _serialize_case(_case_or_404(db, case.id, user.id))


@router.get("/cases/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db)):
    user = _workspace_user(db)
    return _serialize_case(_case_or_404(db, case_id, user.id))


@router.post("/cases/{case_id}/documents", status_code=201)
async def upload_document(case_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    user = _workspace_user(db)
    case = _case_or_404(db, case_id, user.id)
    settings = get_settings()
    if len(case.documents) >= settings.max_documents_per_case:
        raise HTTPException(status_code=413, detail="The case document limit has been reached.")
    raw = await file.read(settings.max_upload_bytes + 1)
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {settings.max_upload_bytes // (1024 * 1024)} MB limit",
        )
    filename = Path(file.filename or "upload").name
    digest = hashlib.sha256(raw).hexdigest()
    existing = db.scalar(
        select(CaseDocument).where(
            CaseDocument.case_id == case.id,
            CaseDocument.content_hash == digest,
        )
    )
    if existing:
        return {
            "document": {
                "id": existing.id,
                "filename": existing.filename,
                "char_count": existing.char_count,
                "chunks": len(existing.chunks),
                "duplicate": True,
            }
        }
    try:
        extracted = extract_text(filename, raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not extracted:
        raise HTTPException(status_code=422, detail="No readable text found in this file")
    chunks = split_into_chunks(extracted)
    embeddings = embed_documents(chunks)
    document = CaseDocument(
        case_id=case.id,
        user_id=user.id,
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        content_hash=digest,
        byte_size=len(raw),
        content=raw,
        extracted_text=extracted,
        char_count=len(extracted),
    )
    db.add(document)
    db.flush()
    for index, chunk in enumerate(chunks):
        db.add(
            DocumentChunk(
                document_id=document.id,
                case_id=case.id,
                user_id=user.id,
                chunk_index=index,
                text=chunk,
                content_hash=hashlib.sha256(chunk.encode("utf-8")).hexdigest(),
                embedding=embeddings[index],
                metadata_json={"filename": filename},
            )
        )
    db.add(
        AgentEvent(
            case_id=case.id,
            user_id=user.id,
            agent="Document Ingestion",
            status="completed",
            summary=f"Extracted {len(extracted):,} characters and indexed {len(chunks)} chunks from {filename}.",
            details={"filename": filename, "chunks": len(chunks), "embedding_mode": settings.resolved_embedding_provider},
        )
    )
    case.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "document": {
            "id": document.id,
            "filename": filename,
            "char_count": len(extracted),
            "chunks": len(chunks),
            "duplicate": False,
        }
    }


@router.post("/cases/{case_id}/analyze")
async def analyze_case(case_id: str, db: Session = Depends(get_db)):
    user = _workspace_user(db)
    case = _case_or_404(db, case_id, user.id)
    if case.status == "analyzing":
        raise HTTPException(status_code=409, detail="Analysis is already running")
    case.status = "analyzing"
    thread_id = case.graph_thread_id or case.id
    case.graph_thread_id = thread_id
    db.commit()
    config = {"configurable": {"thread_id": thread_id}}
    try:
        workflow = get_compiled_graph()
        result = await workflow.ainvoke(
            {
                "case_id": case.id,
                "user_id": user.id,
                "title": case.title,
                "category": case.category,
                "description": case.description,
                "requested_outcome": case.requested_outcome,
                "documents": [{"id": document.id, "filename": document.filename} for document in case.documents],
                "events": [],
            },
            config=config,
        )
        _persist_graph_result(db, case, result, user.id)
        if result.get("__interrupt__"):
            case.status = "awaiting_approval"
            case.approval_status = "pending"
        else:
            case.status = "completed"
        db.commit()
        db.expire_all()
    except Exception as exc:
        logger.exception("ResolveFlow analysis failed for case %s", case_id)
        db.rollback()
        failed_case = _case_or_404(db, case_id, user.id)
        failed_case.status = "analysis_failed"
        db.commit()
        detail = f"Analysis failed: {type(exc).__name__}."
        if get_settings().environment != "production":
            detail += f" {str(exc)[:500]}"
        raise HTTPException(status_code=500, detail=detail) from exc
    return _serialize_case(_case_or_404(db, case.id, user.id))


@router.post("/cases/{case_id}/approval")
async def update_approval(case_id: str, payload: ApprovalRequest, db: Session = Depends(get_db)):
    user = _workspace_user(db)
    case = _case_or_404(db, case_id, user.id)
    if not case.communication.get("body"):
        raise HTTPException(status_code=409, detail="Run analysis and generate a draft before reviewing it")
    if not case.graph_thread_id:
        raise HTTPException(status_code=409, detail="No resumable workflow is available for this case")
    config = {"configurable": {"thread_id": case.graph_thread_id}}
    try:
        result = await get_compiled_graph().ainvoke(
            Command(resume={"decision": payload.decision, "note": payload.note}),
            config=config,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not resume the approval workflow: {type(exc).__name__}. Check backend logs.",
        ) from exc
    _persist_graph_result(db, case, result, user.id)
    if result.get("__interrupt__"):
        case.status = "awaiting_approval"
        case.approval_status = "changes_requested"
    elif payload.decision == "approve":
        case.status = "approved"
        case.approval_status = "approved_by_user"
    else:
        case.status = "closed"
        case.approval_status = "rejected"
    db.commit()
    db.expire_all()
    return _serialize_case(_case_or_404(db, case.id, user.id))


@router.post("/demo/seed", status_code=201)
def create_demo_case(db: Session = Depends(get_db)):
    user = _workspace_user(db)
    existing = db.scalar(
        select(Case).where(
            Case.user_id == user.id,
            Case.title == "Delivery marked complete, but parcel never arrived",
        )
    )
    if existing:
        return _serialize_case(_case_or_404(db, existing.id, user.id))
    case = Case(
        user_id=user.id,
        title="Delivery marked complete, but parcel never arrived",
        category="delivery",
        description=(
            "My order is marked as delivered in the shopping app, but I did not receive the parcel. "
            "I checked with the reception desk and immediate neighbours, and nobody has accepted it. "
            "I want the seller to investigate and either deliver the item or provide a refund if the "
            "parcel cannot be located."
        ),
        requested_outcome="Locate and deliver the parcel, or issue a refund if it is lost.",
        status="draft",
    )
    db.add(case)
    db.flush()
    sample_text = (
        "ORDER CONFIRMATION\nMerchant: Northstar Home\nOrder reference: NSH-48291\n"
        "Order date: 12 December 2026\nItem: Wireless desk lamp\nTotal paid: INR 2,499\n\n"
        "DELIVERY STATUS SCREENSHOT\nOrder reference: NSH-48291\nStatus: Delivered\n"
        "Delivery date: 18 December 2026\nProof of delivery: Not available in the screenshot\n\n"
        "CUSTOMER NOTE\nThe customer reports that the parcel was not received. Reception desk and "
        "nearby neighbours were checked. No recipient was identified."
    )
    raw = sample_text.encode("utf-8")
    document = CaseDocument(
        case_id=case.id,
        user_id=user.id,
        filename="sample-order-and-delivery-evidence.txt",
        content_type="text/plain",
        content_hash=hashlib.sha256(raw).hexdigest(),
        byte_size=len(raw),
        content=raw,
        extracted_text=sample_text,
        char_count=len(sample_text),
    )
    db.add(document)
    db.flush()
    chunks = split_into_chunks(sample_text)
    embeddings = embed_documents(chunks)
    for index, chunk in enumerate(chunks):
        db.add(
            DocumentChunk(
                document_id=document.id,
                case_id=case.id,
                user_id=user.id,
                chunk_index=index,
                text=chunk,
                content_hash=hashlib.sha256(chunk.encode("utf-8")).hexdigest(),
                embedding=embeddings[index],
                metadata_json={"filename": document.filename},
            )
        )
    db.add(
        AgentEvent(
            case_id=case.id,
            user_id=user.id,
            agent="Demo Setup",
            status="completed",
            summary="Created a sample delivery dispute with an example order and delivery record.",
            details={"demo": True},
        )
    )
    db.commit()
    return _serialize_case(_case_or_404(db, case.id, user.id))
