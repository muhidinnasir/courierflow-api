"""Authentication, RBAC self-signup restriction, and refresh-token reuse tests."""

from fastapi.testclient import TestClient


def test_register_login_me_and_logout(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Alice@Example.com",
            "full_name": "Alice Customer",
            "password": "StrongPassword123!",
            "role": "customer",
        },
    )
    assert reg.status_code == 201, reg.text
    tokens = reg.json()
    assert tokens["user"]["email"] == "alice@example.com"
    assert tokens["user"]["role"] == "customer"

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["full_name"] == "Alice Customer"

    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert logout.status_code == 204

    after_logout = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert after_logout.status_code == 401


def test_duplicate_email_rejected(client: TestClient) -> None:
    payload = {
        "email": "dup@example.com",
        "full_name": "First User",
        "password": "StrongPassword123!",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    dup = client.post("/api/v1/auth/register", json=payload)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"


def test_privileged_role_self_registration_blocked(client: TestClient) -> None:
    for forbidden_role in ("admin", "dispatcher"):
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{forbidden_role}@example.com",
                "full_name": "Privilege Escalation Attempt",
                "password": "StrongPassword123!",
                "role": forbidden_role,
            },
        )
        assert response.status_code == 422


def test_refresh_token_rotation_revokes_family_on_reuse(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "rotate@example.com",
            "full_name": "Rotation User",
            "password": "StrongPassword123!",
        },
    )
    token_v1 = reg.json()["refresh_token"]

    rot1 = client.post("/api/v1/auth/refresh", json={"refresh_token": token_v1})
    assert rot1.status_code == 200
    token_v2 = rot1.json()["refresh_token"]
    assert token_v2 != token_v1

    # Replaying old rotated token revokes the whole family, including token_v2.
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": token_v1})
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    subsequent = client.post("/api/v1/auth/refresh", json={"refresh_token": token_v2})
    assert subsequent.status_code == 401
