from bson import ObjectId
from fastapi.testclient import TestClient

from app.core.security import create_token_pair


def _authorize(client: TestClient, role: str) -> tuple[dict[str, str], ObjectId]:
    user_id = ObjectId()
    client.app.state.database.users.find_one.return_value = {
        "_id": user_id,
        "full_name": "Example User",
        "email": "user@example.com",
        "department": "IT",
        "role": role,
        "is_active": True,
        "hashed_password": "stored-hash",
    }
    token = create_token_pair(str(user_id), role)["access_token"]
    return {"Authorization": f"Bearer {token}"}, user_id


def test_root_endpoint(client: TestClient):
    """Test the root endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Welcome to HelpDeskPro API"
    assert data["application"] == "HelpDeskPro"


def test_health_endpoint(client: TestClient):
    """Test the health endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["application"] == "HelpDeskPro"
    assert "timestamp" in data


def test_readiness_endpoint(client: TestClient):
    """Test the database readiness endpoint."""
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "available"}
    client.app.state.mongo_client.admin.command.assert_called_once_with("ping")


def test_create_ticket_uses_authenticated_reporter(client: TestClient):
    """Test ticket creation and server-managed fields."""
    database = client.app.state.database
    headers, user_id = _authorize(client, "EMPLOYEE")
    ticket_id = ObjectId()
    database.tickets.insert_one.return_value.inserted_id = ticket_id

    response = client.post(
        "/api/v1/tickets/",
        headers=headers,
        json={
            "title": "Laptop is not starting",
            "description": "My office laptop is not powering on.",
            "category": "HARDWARE",
        },
    )

    assert response.status_code == 201
    ticket = response.json()["ticket"]
    assert ticket["id"] == str(ticket_id)
    assert ticket["status"] == "OPEN"
    assert ticket["priority"] == "MEDIUM"
    assert ticket["assigned_to"] is None
    assert ticket["reported_by"] == str(user_id)
    database.tickets.insert_one.assert_called_once()


def test_list_tickets_supports_filters_and_pagination(client: TestClient):
    """Test listing with an administrator token and bounded pagination."""
    database = client.app.state.database
    headers, _ = _authorize(client, "ADMIN")
    ticket_id = ObjectId()
    database.tickets.find.return_value.sort.return_value.skip.return_value.limit.return_value = [
        {
            "_id": ticket_id,
            "title": "Laptop is not starting",
            "status": "OPEN",
        }
    ]

    response = client.get(
        "/api/v1/tickets/?skip=10&limit=5&status=OPEN",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["skip"] == 10
    assert response.json()["limit"] == 5
    assert response.json()["tickets"][0]["id"] == str(ticket_id)
    database.tickets.find.assert_called_once_with({"status": "OPEN"})
    database.tickets.find.return_value.sort.assert_called_once_with(
        "created_at",
        -1,
    )
    database.tickets.find.return_value.sort.return_value.skip.assert_called_once_with(
        10,
    )


def test_my_route_is_registered_before_ticket_id_route(client: TestClient):
    headers, user_id = _authorize(client, "EMPLOYEE")
    response = client.get("/api/v1/tickets/my", headers=headers)

    assert response.status_code == 200
    client.app.state.database.tickets.find.assert_called_once_with(
        {"reported_by": str(user_id)}
    )


def test_unassigned_route_is_registered_before_ticket_id_route(client: TestClient):
    headers, _ = _authorize(client, "ADMIN")
    response = client.get("/api/v1/tickets/unassigned", headers=headers)

    assert response.status_code == 200
    client.app.state.database.tickets.find.assert_called_once_with(
        {"assigned_to": None}
    )


def test_read_ticket_endpoint_checks_reporter_ownership(client: TestClient):
    """Test employees can read their own ticket."""
    database = client.app.state.database
    headers, user_id = _authorize(client, "EMPLOYEE")
    ticket_id = ObjectId()
    database.tickets.find_one.return_value = {
        "_id": ticket_id,
        "title": "Laptop is not starting",
        "reported_by": str(user_id),
    }

    response = client.get(f"/api/v1/tickets/{ticket_id}", headers=headers)

    assert response.status_code == 200
    assert response.json()["id"] == str(ticket_id)


def test_update_ticket_endpoint_cannot_change_status_or_assignment(
    client: TestClient,
):
    headers, _ = _authorize(client, "EMPLOYEE")
    response = client.patch(
        f"/api/v1/tickets/{ObjectId()}",
        headers=headers,
        json={"status": "CLOSED", "assigned_to": "technician001"},
    )

    assert response.status_code == 422
    client.app.state.database.tickets.update_one.assert_not_called()


def test_status_update_requires_assignment_for_technician(client: TestClient):
    database = client.app.state.database
    headers, user_id = _authorize(client, "TECHNICIAN")
    ticket_id = ObjectId()
    database.tickets.find_one.side_effect = [
        {"_id": ticket_id, "assigned_to": str(user_id), "status": "OPEN"},
        {"_id": ticket_id, "assigned_to": str(user_id), "status": "IN_PROGRESS"},
    ]
    database.tickets.update_one.return_value.matched_count = 1

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=headers,
        json={"status": "IN_PROGRESS"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "IN_PROGRESS"
    database.tickets.update_one.assert_called_once()


def test_assignment_requires_active_technician(client: TestClient):
    database = client.app.state.database
    headers, admin_id = _authorize(client, "ADMIN")
    technician_id = ObjectId()
    database.users.find_one.side_effect = [
        {
            "_id": admin_id,
            "full_name": "Admin",
            "email": "admin@example.com",
            "department": "IT",
            "role": "ADMIN",
            "is_active": True,
        },
        {
            "_id": technician_id,
            "role": "TECHNICIAN",
            "is_active": True,
        },
    ]
    ticket_id = ObjectId()
    database.tickets.update_one.return_value.matched_count = 1
    database.tickets.find_one.return_value = {
        "_id": ticket_id,
        "assigned_to": str(technician_id),
        "status": "ASSIGNED",
    }

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/assign",
        headers=headers,
        json={"technician_id": str(technician_id)},
    )

    assert response.status_code == 200
    assert response.json()["assigned_to"] == str(technician_id)
    assert response.json()["status"] == "ASSIGNED"


def test_technician_can_assign_ticket_to_self(client: TestClient):
    database = client.app.state.database
    headers, technician_id = _authorize(client, "TECHNICIAN")
    database.users.find_one.side_effect = [
        {
            "_id": technician_id,
            "role": "TECHNICIAN",
            "is_active": True,
        },
        {
            "_id": technician_id,
            "role": "TECHNICIAN",
            "is_active": True,
        },
    ]
    ticket_id = ObjectId()
    database.tickets.update_one.return_value.matched_count = 1
    database.tickets.find_one.return_value = {
        "_id": ticket_id,
        "assigned_to": str(technician_id),
        "status": "ASSIGNED",
    }

    response = client.patch(
        f"/api/v1/tickets/{ticket_id}/assign",
        headers=headers,
        json={"technician_id": str(technician_id)},
    )

    assert response.status_code == 200
    assert response.json()["assigned_to"] == str(technician_id)
    database.tickets.update_one.assert_called_once()


def test_technician_cannot_assign_ticket_to_another_technician(
    client: TestClient,
):
    database = client.app.state.database
    headers, technician_id = _authorize(client, "TECHNICIAN")
    other_technician_id = ObjectId()
    database.users.find_one.side_effect = [
        {
            "_id": technician_id,
            "role": "TECHNICIAN",
            "is_active": True,
        },
    ]

    response = client.patch(
        f"/api/v1/tickets/{ObjectId()}/assign",
        headers=headers,
        json={"technician_id": str(other_technician_id)},
    )

    assert response.status_code == 403
    database.tickets.update_one.assert_not_called()


def test_technician_cannot_view_another_technicians_tickets(
    client: TestClient,
):
    database = client.app.state.database
    headers, current_technician_id = _authorize(client, "TECHNICIAN")
    other_technician_id = ObjectId()
    database.users.find_one.side_effect = [
        {
            "_id": current_technician_id,
            "role": "TECHNICIAN",
            "is_active": True,
        },
        {
            "_id": other_technician_id,
            "role": "TECHNICIAN",
            "is_active": True,
        },
    ]

    response = client.get(
        f"/api/v1/technicians/{other_technician_id}/tickets",
        headers=headers,
    )

    assert response.status_code == 403
    database.tickets.find.assert_not_called()


def test_technician_can_view_own_assigned_tickets(client: TestClient):
    database = client.app.state.database
    headers, technician_id = _authorize(client, "TECHNICIAN")
    database.users.find_one.side_effect = [
        {
            "_id": technician_id,
            "role": "TECHNICIAN",
            "is_active": True,
        },
        {
            "_id": technician_id,
            "role": "TECHNICIAN",
            "is_active": True,
        },
    ]
    ticket_id = ObjectId()
    database.tickets.find.return_value.sort.return_value.skip.return_value.limit.return_value = [
        {"_id": ticket_id, "assigned_to": str(technician_id)}
    ]

    response = client.get(
        f"/api/v1/technicians/{technician_id}/tickets",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1
    database.tickets.find.assert_called_once_with(
        {"assigned_to": str(technician_id)}
    )


def test_delete_ticket_endpoint_is_admin_only(client: TestClient):
    headers, _ = _authorize(client, "ADMIN")
    database = client.app.state.database
    ticket_id = ObjectId()
    database.tickets.find_one.return_value = {
        "_id": ticket_id,
        "title": "Laptop is not starting",
    }
    database.tickets.delete_one.return_value.deleted_count = 1

    response = client.delete(
        f"/api/v1/tickets/{ticket_id}",
        headers=headers,
    )

    assert response.status_code == 204
    database.tickets.delete_one.assert_called_once()


def test_invalid_ticket_priority_is_rejected(client: TestClient):
    """Test that unsupported priority values fail request validation."""
    headers, _ = _authorize(client, "EMPLOYEE")
    response = client.post(
        "/api/v1/tickets/",
        headers=headers,
        json={
            "title": "Laptop is not starting",
            "description": "My office laptop is not powering on.",
            "category": "HARDWARE",
            "priority": "URGENT",
        },
    )

    assert response.status_code == 422
    client.app.state.database.tickets.insert_one.assert_not_called()


def test_openapi_documents_ticket_and_technician_routes(client: TestClient):
    """Test OpenAPI docs include the ticket and technician APIs."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/tickets/" in paths
    assert "/api/v1/tickets/my" in paths
    assert "/api/v1/technicians/{technician_id}/tickets" in paths
