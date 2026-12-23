from __future__ import annotations

import json
import operator
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict
from urllib.parse import urlparse

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents.checkpointer import get_checkpointer
from app.agents.specialists import run_specialist
from app.agents.tools import classify_source
from app.config import get_settings
from app.services.retrieval import retrieve_case_chunks
from app.services.tavily_search import search_web


def _merge_mode(left: str | None, right: str | None) -> str:
    values = {left, right}
    if "llm" in values:
        return "llm"
    if "fallback_after_llm_error" in values:
        return "fallback_after_llm_error"
    return right or left or "demo"


def _add_usage(left: dict | None, right: dict | None) -> dict:
    left = left or {}
    right = right or {}
    return {
        "input_tokens": int(left.get("input_tokens") or 0) + int(right.get("input_tokens") or 0),
        "output_tokens": int(left.get("output_tokens") or 0) + int(right.get("output_tokens") or 0),
        "measured": bool(left.get("measured") or right.get("measured")),
    }


class ResolutionState(TypedDict, total=False):
    case_id: str
    user_id: str
    title: str
    category: str
    description: str
    requested_outcome: str
    documents: list[dict[str, Any]]
    intake: dict[str, Any]
    document_analysis: dict[str, Any]
    research: dict[str, Any]
    evidence: dict[str, Any]
    plan: dict[str, Any]
    communication: dict[str, Any]
    follow_up: dict[str, Any]
    summary: dict[str, Any]
    approval: dict[str, Any]
    research_passes: int
    revision_count: int
    events: Annotated[list[dict[str, Any]], operator.add]
    mode: Annotated[str, _merge_mode]
    token_usage: Annotated[dict[str, Any], _add_usage]


def evidence_route(state: ResolutionState) -> str:
    evidence = state.get("evidence") or {}
    conflicts = evidence.get("conflicts") or []
    passes = int(state.get("research_passes") or 0)
    if conflicts and passes < 2:
        return "more_research"
    readiness = evidence.get("readiness")
    missing = evidence.get("missing_evidence") or []
    if readiness in {"needs_information", "weak"} or missing:
        return "request_info"
    return "planner"


def approval_route(state: ResolutionState) -> str:
    decision = (state.get("approval") or {}).get("decision")
    if decision == "approve":
        return "followup"
    if decision == "reject":
        return "summary"
    if int(state.get("revision_count") or 0) >= 2:
        return "summary"
    return "communication"


def _paused(case_id: str) -> bool:
    from app.database import SessionLocal
    from app.models import Case

    db = SessionLocal()
    try:
        case = db.get(Case, case_id)
        return bool(case and case.control_flag == "pause")
    finally:
        db.close()


def _guard(case_id: str) -> None:
    if _paused(case_id):
        interrupt({"type": "paused", "case_id": case_id, "sends_email": False})


def _event(agent: str, summary: str, details: dict[str, Any] | None = None, status: str = "completed") -> dict[str, Any]:
    return {"agent": agent, "summary": summary, "status": status, "details": details or {}}


def _over_budget(state: ResolutionState) -> bool:
    usage = state.get("token_usage") or {}
    if not usage.get("measured"):
        return False
    total = int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
    return total >= get_settings().max_case_tokens


def _research_queries(state: ResolutionState) -> list[str]:
    intake = state.get("intake") or {}
    entity = intake.get("entity") or ""
    category = intake.get("category") or state.get("category") or "customer complaint"
    base = f"{entity} {category} official support policy".strip()
    queries = [base, f"{entity} refund warranty complaint process".strip()]
    reference = intake.get("reference_id")
    if reference and entity:
        queries.append(f"{entity} order support {reference}")
    deduped: list[str] = []
    for query in queries:
        if query and query not in deduped:
            deduped.append(query)
    return deduped[: get_settings().max_search_queries]


def _official_rank(url: str) -> int:
    label = classify_source(url, None)
    return {"government": 0, "possible_official_domain": 1, "general_web": 2, "low_signal": 3}.get(label, 2)


def build_resolution_graph() -> StateGraph:
    async def intake_node(state: ResolutionState):
        _guard(state["case_id"])
        if _over_budget(state):
            data = {"issue_summary": state["description"][:500], "confidence": "insufficient", "confidence_reason": "Case token budget was already reached.", "missing_information": [], "category": state.get("category", "other"), "requested_outcome": state.get("requested_outcome") or "", "dates": [], "ambiguities": []}
            return {"intake": data, "mode": "demo", "events": [_event("Intake Agent", "Skipped the model because the case token budget was reached.", data)]}
        prompt = (
            f"Case title: {state['title']}\nCategory hint: {state['category']}\n"
            f"User description: {state['description']}\nRequested outcome: {state.get('requested_outcome', '')}\n"
            "Extract facts without guessing."
        )

        def fallback() -> dict[str, Any]:
            return {
                "category": state.get("category", "other"),
                "entity": None,
                "reference_id": None,
                "dates": [],
                "amount": None,
                "currency": None,
                "issue_summary": state["description"][:500],
                "requested_outcome": state.get("requested_outcome") or "A fair resolution",
                "missing_information": ["organization name", "order or reference number", "relevant date"],
                "ambiguities": ["Demo mode cannot confirm which details the user considers essential."],
                "confidence": "low",
                "confidence_reason": "Demo mode uses the user's text only and does not call a model.",
            }

        data, mode, usage = await run_specialist("intake", state["case_id"], state["user_id"], prompt, fallback)
        return {"intake": data, "mode": mode, "token_usage": usage, "events": [_event("Intake Agent", "Classified the issue and extracted the stated facts.", data)]}

    async def document_node(state: ResolutionState):
        _guard(state["case_id"])
        excerpts = retrieve_case_chunks(state["case_id"], state["description"], limit=8, user_id=state.get("user_id"))
        source_text = "\n\n".join(item["fenced"] for item in excerpts)
        prompt = (
            f"Case facts: {json.dumps(state.get('intake', {}), ensure_ascii=False)}\n"
            f"Uploaded evidence excerpts:\n{source_text or 'No documents uploaded.'}\n"
            "Extract only source-supported facts."
        )

        def fallback() -> dict[str, Any]:
            return {
                "summary": f"Retrieved {len(excerpts)} relevant document chunks." if excerpts else "No supporting documents have been uploaded yet.",
                "facts": [
                    {
                        "claim": item["text"][:320],
                        "source": item["filename"],
                        "excerpt": item["text"][:320],
                        "page": item.get("page_number"),
                        "kind": "document",
                    }
                    for item in excerpts[:6]
                ],
                "conflicts": [],
                "limitations": [] if excerpts else ["No uploaded evidence is available."],
            }

        data, mode, usage = await run_specialist("document", state["case_id"], state["user_id"], prompt, fallback)
        return {
            "document_analysis": data,
            "mode": mode,
            "token_usage": usage,
            "events": [_event("Document Intelligence", data.get("summary", "Reviewed uploaded evidence."), data)],
        }

    async def research_node(state: ResolutionState):
        _guard(state["case_id"])
        passes = int(state.get("research_passes") or 0) + 1
        collected: list[dict[str, Any]] = []
        seen: set[str] = set()
        search_note = "Live web research is disabled in demo mode. No citations were created."
        settings = get_settings()
        live = settings.resolved_llm_provider != "demo" and bool(settings.tavily_api_key)
        if live and not _over_budget(state):
            for query in _research_queries(state):
                try:
                    result = search_web(query)
                except Exception as exc:
                    search_note = f"Web search failed ({type(exc).__name__}). No substitute citations were created."
                    break
                if not result.get("available"):
                    search_note = result.get("message") or search_note
                    break
                search_note = ""
                for item in result.get("results", []):
                    url = item.get("url") or ""
                    if not url or url in seen:
                        continue
                    seen.add(url)
                    collected.append(
                        {
                            "claim": "Public snippet retrieved by search. It has not been independently verified.",
                            "source_title": item.get("title") or urlparse(url).netloc,
                            "url": url,
                            "excerpt": (item.get("content") or "")[:500],
                            "retrieved_at": item.get("retrieved_at") or datetime.now(timezone.utc).isoformat(),
                            "confidence": "low",
                            "source_classification": classify_source(url, (state.get("intake") or {}).get("entity")),
                            "query": query,
                        }
                    )
            collected.sort(key=lambda item: _official_rank(item["url"]))
        allowed_urls = {item["url"] for item in collected}

        def fallback() -> dict[str, Any]:
            return {
                "research_status": "retrieved" if collected else "not_configured",
                "findings": collected,
                "recommended_policy_checks": [
                    "Check the organization's official returns, refund, or warranty page",
                    "Check the order page and the stated delivery or refund timeline",
                    "Use the support channel shown in the user's own account",
                ],
                "limitations": [search_note] if search_note else ["Snippets are untrusted and may be incomplete."],
                "sources_are_live": bool(collected),
            }

        if settings.resolved_llm_provider == "demo" or _over_budget(state):
            data, mode, usage = fallback(), "demo", {"input_tokens": 0, "output_tokens": 0, "measured": False}
        else:
            prompt = (
                "Summarize only these retrieved sources. Do not add URLs.\n"
                f"Issue: {state['description']}\nSources:\n{json.dumps(collected, ensure_ascii=False)[:8000]}"
            )
            data, mode, usage = await run_specialist("research", state["case_id"], state["user_id"], prompt, fallback)
            findings = []
            for finding in data.get("findings") or []:
                url = finding.get("url") or ""
                if url in allowed_urls:
                    findings.append(finding)
            if collected and not findings:
                findings = collected
            data["findings"] = findings
            data["sources_are_live"] = bool(findings)
            data["research_status"] = "retrieved" if findings else data.get("research_status") or "not_configured"
        summary = f"Research status: {data.get('research_status', 'completed')}"
        return {
            "research": data,
            "research_passes": passes,
            "mode": mode,
            "token_usage": usage,
            "events": [_event("Policy Research", summary, data)],
        }

    async def evidence_node(state: ResolutionState):
        _guard(state["case_id"])
        prompt = (
            f"Audit the complaint, documents, and research.\nDescription: {state['description']}\n"
            f"Intake: {json.dumps(state.get('intake', {}), ensure_ascii=False)}\n"
            f"Documents: {json.dumps(state.get('document_analysis', {}), ensure_ascii=False)}\n"
            f"Research: {json.dumps(state.get('research', {}), ensure_ascii=False)}"
        )

        def fallback() -> dict[str, Any]:
            facts = [item.get("claim", "") for item in state.get("document_analysis", {}).get("facts", [])[:5]]
            missing = list(state.get("intake", {}).get("missing_information") or [])
            if not state.get("documents"):
                missing.append("invoice, order confirmation, or a screenshot showing the issue")
            conflicts = list(state.get("document_analysis", {}).get("conflicts") or [])
            if conflicts:
                readiness = "conflicting"
                confidence = "low"
                score = 25
            elif facts and not missing:
                readiness = "ready"
                confidence = "medium"
                score = 75
            elif facts:
                readiness = "needs_information"
                confidence = "low"
                score = 50
            else:
                readiness = "needs_information"
                confidence = "insufficient"
                score = 25
            return {
                "evidence_score": score,
                "confidence": confidence,
                "confidence_reason": "Demo audit uses uploaded excerpts and stated gaps. It is not a calibrated probability or a legal finding.",
                "verified_facts": facts,
                "supported_claims": facts,
                "unverified_claims": missing,
                "missing_evidence": missing,
                "conflicts": conflicts,
                "readiness": readiness,
                "rationale": "Deterministic demo assessment. Document text supports only the stored excerpts.",
                "recommended_next_steps": ["Add the missing items before relying on a complaint."] if missing else ["Review the draft before doing anything externally."],
            }

        data, mode, usage = await run_specialist("evidence", state["case_id"], state["user_id"], prompt, fallback)
        return {"evidence": data, "mode": mode, "token_usage": usage, "events": [_event("Evidence Auditor", f"Evidence readiness: {data.get('readiness', 'review')}", data)]}

    async def request_info_node(state: ResolutionState):
        missing = state.get("evidence", {}).get("missing_evidence") or []
        data = {
            "objective": state.get("requested_outcome") or "Collect the missing information before a formal complaint.",
            "strategy": "Ask the user to complete the missing evidence before any external message is sent.",
            "why_selected": "The evidence audit did not have enough supported facts for a stronger path.",
            "steps": [{"title": "Complete the missing details", "description": f"Provide: {', '.join(missing) or 'the items listed by the auditor'}", "priority": "high"}],
            "escalation_path": ["Use the organization's own support channel only after the user reviews a draft."],
            "risks": ["A complaint without reference details can stall."],
            "assumptions": [],
            "information_still_required": missing,
        }
        return {"plan": data, "events": [_event("Resolution Planner", "Prepared an information-gathering plan because evidence is incomplete.", data)]}

    async def planner_node(state: ResolutionState):
        _guard(state["case_id"])
        prompt = (
            f"Create a practical resolution plan.\nCase: {state['description']}\n"
            f"Evidence: {json.dumps(state.get('evidence', {}), ensure_ascii=False)}\n"
            f"Research: {json.dumps(state.get('research', {}), ensure_ascii=False)}"
        )

        def fallback() -> dict[str, Any]:
            return {
                "objective": state.get("requested_outcome") or "Obtain a documented response.",
                "strategy": "Contact the organization through its own support route with a short timeline and the uploaded evidence the user chooses to share.",
                "why_selected": "The available material supports a factual request, not a promise about the outcome.",
                "steps": [
                    {"title": "Confirm the reference details", "description": "Check the order or account reference, date, amount, and current status against the uploads.", "priority": "high"},
                    {"title": "Read the current public policy", "description": "Use only pages you can open yourself, or sources listed with URLs in this case.", "priority": "medium"},
                    {"title": "Send a factual request yourself", "description": "Review the draft and send it from your own account if you choose to.", "priority": "high"},
                ],
                "escalation_path": ["Follow the organization's published complaint route if the first reply is incomplete."],
                "risks": ["The outcome depends on the organization's policy and on facts that can be verified."],
                "assumptions": ["The user is allowed to share the uploaded documents."],
                "information_still_required": state.get("evidence", {}).get("missing_evidence") or [],
            }

        data, mode, usage = await run_specialist("planner", state["case_id"], state["user_id"], prompt, fallback)
        return {"plan": data, "mode": mode, "token_usage": usage, "events": [_event("Resolution Planner", data.get("strategy", "Prepared a resolution plan."), data)]}

    async def communication_node(state: ResolutionState):
        _guard(state["case_id"])
        note = (state.get("approval") or {}).get("note") or ""
        prompt = (
            f"Draft a support email for human review. Do not send it.\nTitle: {state['title']}\n"
            f"Description: {state['description']}\nOutcome: {state.get('requested_outcome', '')}\n"
            f"Evidence: {json.dumps(state.get('document_analysis', {}), ensure_ascii=False)[:4000]}\n"
            f"Plan: {json.dumps(state.get('plan', {}), ensure_ascii=False)[:3000]}\n"
            f"User change request: {note}"
        )

        def fallback() -> dict[str, Any]:
            citations = []
            for fact in (state.get("document_analysis") or {}).get("facts", [])[:3]:
                if fact.get("source"):
                    citations.append(f"{fact.get('source')} page {fact.get('page') or 1}")
            return {
                "subject": f"Request for assistance: {state['title']}",
                "body": (
                    "Hello,\n\nI am writing about the following issue:\n\n"
                    + state["description"]
                    + "\n\nI would like your help reviewing this and explaining the next step. "
                    "I can attach the documents I already have. Please let me know if anything else is required.\n\n"
                    "Thank you,\n[Your name]"
                ),
                "tone": "polite and factual",
                "placeholders": ["[Your name]"],
                "safety_notes": [
                    "This is a draft. ResolveFlow did not send it.",
                    "Remove details you do not want to share before sending it yourself.",
                ],
                "citations": citations,
            }

        data, mode, usage = await run_specialist("communication", state["case_id"], state["user_id"], prompt, fallback)
        data["sent"] = False
        return {"communication": data, "mode": mode, "token_usage": usage, "events": [_event("Communication Writer", "Prepared a draft for human review. Nothing was sent.", {"subject": data.get("subject"), "citations": data.get("citations", [])})]}

    def approval_node(state: ResolutionState):
        decision = interrupt(
            {
                "type": "approval",
                "action": "review_communication_draft",
                "sends_email": False,
                "subject": (state.get("communication") or {}).get("subject"),
                "body": (state.get("communication") or {}).get("body"),
                "tone": (state.get("communication") or {}).get("tone"),
                "citations": (state.get("communication") or {}).get("citations") or [],
            }
        )
        if not isinstance(decision, dict):
            decision = {"decision": "reject", "note": "The approval response was not understood."}
        choice = decision.get("decision")
        if choice not in {"approve", "request_changes", "reject"}:
            choice = "reject"
        communication = dict(state.get("communication") or {})
        if decision.get("edited_body"):
            communication["body"] = str(decision["edited_body"])[:20_000]
            communication["sent"] = False
        if decision.get("edited_subject"):
            communication["subject"] = str(decision["edited_subject"])[:300]
        revisions = int(state.get("revision_count") or 0)
        if choice == "request_changes":
            revisions += 1
        summaries = {
            "approve": "User approved the draft. No email was sent by ResolveFlow.",
            "request_changes": "User requested changes to the proposed resolution.",
            "reject": "User rejected the proposed communication. No email was sent.",
        }
        return {
            "approval": {"decision": choice, "note": str(decision.get("note") or "")[:2000]},
            "communication": communication,
            "revision_count": revisions,
            "events": [_event("Human Review", summaries[choice], {"decision": choice, "note": decision.get("note", ""), "sends_email": False}, status=choice)],
        }

    async def followup_node(state: ResolutionState):
        def fallback() -> dict[str, Any]:
            return {
                "status_assessment": "The draft was approved. The user still has to send it, if they want to, from their own account.",
                "pending_actions": [
                    "Copy or download the draft and send it yourself if you still want to contact support.",
                    "Save any reply you receive back on this case.",
                ],
                "reminders": ["Look for a reply in three business days."],
                "resolved": False,
                "notes": "ResolveFlow did not send an email or contact the organization.",
            }

        prompt = f"Create follow-up reminders for an approved draft that was not sent.\nPlan: {json.dumps(state.get('plan', {}), ensure_ascii=False)[:2000]}"
        data, mode, usage = await run_specialist("followup", state["case_id"], state["user_id"], prompt, fallback)
        return {"follow_up": data, "mode": mode, "token_usage": usage, "events": [_event("Follow-up Agent", data.get("status_assessment", "Recorded follow-up reminders."), data)]}

    def summary_node(state: ResolutionState):
        decision = (state.get("approval") or {}).get("decision")
        if decision == "approve":
            text = "Draft approved by the user. No email was sent by ResolveFlow."
        elif decision == "reject":
            text = "Draft rejected by the user. No email was sent by ResolveFlow."
        else:
            text = "The revision limit was reached. Edit the draft directly or close the case."
        data = {"text": text, "decision": decision or "unspecified"}
        return {"summary": data, "events": [_event("Case Summary", text, data)]}

    graph = StateGraph(ResolutionState)
    for name, node in (
        ("intake", intake_node),
        ("document_analysis", document_node),
        ("research", research_node),
        ("evidence_audit", evidence_node),
        ("request_info", request_info_node),
        ("planner", planner_node),
        ("communication", communication_node),
        ("approval", approval_node),
        ("followup", followup_node),
        ("summary", summary_node),
    ):
        graph.add_node(name, node)
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "document_analysis")
    graph.add_edge("document_analysis", "research")
    graph.add_edge("research", "evidence_audit")
    graph.add_conditional_edges("evidence_audit", evidence_route, {"more_research": "research", "request_info": "request_info", "planner": "planner"})
    graph.add_edge("request_info", "communication")
    graph.add_edge("planner", "communication")
    graph.add_edge("communication", "approval")
    graph.add_conditional_edges("approval", approval_route, {"followup": "followup", "communication": "communication", "summary": "summary"})
    graph.add_edge("followup", "summary")
    graph.add_edge("summary", END)
    return graph


_compiled = None


def get_compiled_graph():
    global _compiled
    if _compiled is None:
        _compiled = build_resolution_graph().compile(checkpointer=get_checkpointer())
    return _compiled


def reset_compiled_graph() -> None:
    global _compiled
    _compiled = None
