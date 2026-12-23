from __future__ import annotations


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "connected"


def test_create_case_and_upload_document(client):
    created = client.post("/api/cases", json={
        "title": "Refund has not arrived",
        "category": "refund",
        "description": "My cancelled order was refunded according to the app, but the money has not appeared in my account.",
        "requested_outcome": "Confirm the refund status and expected date.",
    })
    assert created.status_code == 201
    case = created.json()

    uploaded = client.post(
        f"/api/cases/{case['id']}/documents",
        files={"file": ("receipt.txt", b"Order ID: RF-9382\nPaid: INR 1800\nStatus: Refund initiated", "text/plain")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["document"]["chunks"] >= 1

    detail = client.get(f"/api/cases/{case['id']}").json()
    assert len(detail["documents"]) == 1


def test_demo_workflow_and_human_approval(client):
    seeded = client.post("/api/demo/seed")
    assert seeded.status_code == 201
    case_id = seeded.json()["id"]

    analysis = client.post(f"/api/cases/{case_id}/analyze")
    assert analysis.status_code == 200, analysis.text
    body = analysis.json()
    assert body["status"] == "awaiting_approval"
    assert body["analysis_mode"] == "demo"
    assert body["communication"]["subject"]
    assert len(body["events"]) >= 6

    approval = client.post(f"/api/cases/{case_id}/approval", json={"decision": "approve", "note": "Reviewed the generated draft."})
    assert approval.status_code == 200
    assert approval.json()["approval_status"] == "approved_by_user"
    assert approval.json()["status"] == "approved"
    assert "No email was sent" in approval.json()["events"][-1]["summary"]


def test_demo_seed_is_idempotent(client):
    first = client.post("/api/demo/seed").json()
    second = client.post("/api/demo/seed").json()
    assert first["id"] == second["id"]
