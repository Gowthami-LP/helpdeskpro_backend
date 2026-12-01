from bson import ObjectId
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.dependencies import require_roles
from app.core.security import create_token_pair, decode_token, hash_password


def test_register_creates_employee_and_never_returns_password_hash(
    client: TestClient,
):
    database = client.app.state.database
    user_id = ObjectId()
    user_document = {
        "_id": user_id,
        "full_name": "Example Employee",
        "email": "employee@example.com",
        "department": "IT",
        "role": "EMPLOYEE",
        "is_active": True,
        "hashed_password": "stored-hash",
    }
    database.users.find_one.side_effect = [None, user_document]
    database.users.insert_one.return_value.inserted_id = user_id

    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Example Employee",
            "email": "Employee@Example.com",
            "password": "correct-horse-battery",
            "department": "IT",
        },
    )

    assert response.status_code == 201
    assert response.json()["role"] == "EMPLOYEE"
    assert "hashed_password" not in response.json()
    inserted_user = database.users.insert_one.call_args.args[0]
    assert inserted_user["email"] == "employee@example.com"
    assert inserted_user["role"] == "EMPLOYEE"
    assert "password" not in inserted_user
    assert inserted_user["hashed_password"] != "correct-horse-battery"


def test_registration_does_not_allow_client_selected_role(client: TestClient):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Example Employee",
            "email": "employee@example.com",
            "password": "correct-horse-battery",
            "department": "IT",
            "role": "ADMIN",
        },
    )

    assert response.status_code == 422
    client.app.state.database.users.insert_one.assert_not_called()


def test_registration_rejects_empty_password(client: TestClient):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Admin",
            "email": "admin@gmail.com",
            "password": "",
            "department": "IT",
        },
    )

    assert response.status_code == 422
    assert any(
        error["loc"] == ["body", "password"]
        for error in response.json()["detail"]
    )
    client.app.state.database.users.insert_one.assert_not_called()


def test_duplicate_registration_returns_conflict(client: TestClient):
    database = client.app.state.database
    database.users.find_one.return_value = {"_id": ObjectId()}

    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Example Employee",
            "email": "employee@example.com",
            "password": "correct-horse-battery",
            "department": "IT",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Email is already registered"
    database.users.insert_one.assert_not_called()


def test_login_returns_access_and_refresh_tokens(client: TestClient):
    database = client.app.state.database
    user_id = ObjectId()
    database.users.find_one.return_value = {
        "_id": user_id,
        "full_name": "Example Employee",
        "email": "employee@example.com",
        "department": "IT",
        "role": "EMPLOYEE",
        "is_active": True,
        "hashed_password": hash_password("correct-horse-battery"),
    }

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "Employee@Example.com",
            "password": "correct-horse-battery",
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["token_type"].lower() == "bearer"
    assert decode_token(result["access_token"])["type"] == "access"
    assert decode_token(result["refresh_token"])["type"] == "refresh"
    assert "hashed_password" not in result["user"]


def test_admin_login_returns_tokens_for_admin(client: TestClient):
    database = client.app.state.database
    user_id = ObjectId()
    database.users.find_one.return_value = {
        "_id": user_id,
        "full_name": "Example Admin",
        "email": "admin@example.com",
        "department": "IT",
        "role": "ADMIN",
        "is_active": True,
        "hashed_password": hash_password("correct-horse-battery"),
    }

    response = client.post(
        "/api/v1/auth/admin/login",
        json={
            "email": "admin@example.com",
            "password": "correct-horse-battery",
        },
    )

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "ADMIN"
    assert decode_token(response.json()["access_token"])["sub"] == str(user_id)


def test_admin_login_rejects_non_admin_users(client: TestClient):
    database = client.app.state.database
    database.users.find_one.return_value = {
        "_id": ObjectId(),
        "full_name": "Example Employee",
        "email": "employee@example.com",
        "department": "IT",
        "role": "EMPLOYEE",
        "is_active": True,
        "hashed_password": hash_password("correct-horse-battery"),
    }

    response = client.post(
        "/api/v1/auth/admin/login",
        json={
            "email": "employee@example.com",
            "password": "correct-horse-battery",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator access required"


def test_admin_cannot_use_regular_login(client: TestClient):
    database = client.app.state.database
    database.users.find_one.return_value = {
        "_id": ObjectId(),
        "full_name": "Example Admin",
        "email": "admin@example.com",
        "department": "IT",
        "role": "ADMIN",
        "is_active": True,
        "hashed_password": hash_password("correct-horse-battery"),
    }

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@example.com",
            "password": "correct-horse-battery",
        },
    )

    assert response.status_code == 403
    assert "/api/v1/auth/admin/login" in response.json()["detail"]


def test_profile_uses_database_role_not_token_role(client: TestClient):
    database = client.app.state.database
    user_id = ObjectId()
    database.users.find_one.return_value = {
        "_id": user_id,
        "full_name": "Example Employee",
        "email": "employee@example.com",
        "department": "IT",
        "role": "EMPLOYEE",
        "is_active": True,
        "hashed_password": "stored-hash",
    }
    token = create_token_pair(str(user_id), "ADMIN")["access_token"]

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["role"] == "EMPLOYEE"
    assert "hashed_password" not in response.json()


def test_profile_requires_access_token(client: TestClient):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_refresh_uses_the_current_database_role(client: TestClient):
    database = client.app.state.database
    user_id = ObjectId()
    database.users.find_one.return_value = {
        "_id": user_id,
        "full_name": "Example Employee",
        "email": "employee@example.com",
        "department": "IT",
        "role": "EMPLOYEE",
        "is_active": True,
        "hashed_password": "stored-hash",
    }
    refresh_token = create_token_pair(str(user_id), "ADMIN")["refresh_token"]

    response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 200
    access_claims = decode_token(response.json()["access_token"])
    assert access_claims["role"] == "EMPLOYEE"


def test_role_guard_returns_forbidden_for_insufficient_role():
    check_role = require_roles("ADMIN")

    try:
        check_role({"role": "EMPLOYEE"})
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("Role guard should reject non-admin users")
