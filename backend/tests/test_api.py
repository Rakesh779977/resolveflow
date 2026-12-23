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



def test_authentication_requires_login_and_csrf(client):
    # The fixture is signed in, but mutating requests must carry the session CSRF token.
    client.headers.pop("X-CSRF-Token", None)
    denied = client.post("/api/cases", json={
        "title": "Refund status unclear",
        "category": "refund",
        "description": "The refund has not appeared in my account after cancellation.",
        "requested_outcome": "Confirm the refund date.",
    })
    assert denied.status_code == 403
    assert client.get("/auth/me").status_code == 200


def test_invalid_login_is_rejected(client):
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as anonymous:
        response = anonymous.post("/auth/login", json={
            "email": "missing-user@example.com",
            "password": "wrong-password",
        })
        assert response.status_code == 401
        assert anonymous.get("/api/cases").status_code == 401


def test_cases_are_isolated_between_users(client):
    created = client.post("/api/cases", json={
        "title": "Private refund case",
        "category": "refund",
        "description": "The refund for my cancelled order has not arrived.",
        "requested_outcome": "Confirm the refund status.",
    })
    assert created.status_code == 201
    case_id = created.json()["id"]

    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as other:
        registered = other.post("/auth/register", json={
            "name": "Other User",
            "email": f"other-{case_id}@example.com",
            "password": "other-password-123",
        })
        assert registered.status_code == 201
        other.headers.update({"X-CSRF-Token": registered.json()["csrf_token"]})
        assert other.get(f"/api/cases/{case_id}").status_code == 404
        assert other.get("/api/cases").json() == []
