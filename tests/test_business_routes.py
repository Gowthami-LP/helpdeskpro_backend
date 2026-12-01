from bson import ObjectId
from fastapi.testclient import TestClient

from app.core.security import create_token_pair


def _authorize(
    client: TestClient,
    role: str,
) -> tuple[dict[str, str], ObjectId]:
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


def test_admin_can_create_managed_user_without_returning_hash(
    client: TestClient,
):
    database = client.app.state.database
    headers, _ = _authorize(client, "ADMIN")
    new_user_id = ObjectId()
    database.users.insert_one.return_value.inserted_id = new_user_id

    response = client.post(
        "/api/v1/users/",
        headers=headers,
        json={
            "full_name": "Example Technician",
            "email": "TECH@example.com",
            "password": "secure-password-123",
            "department": "IT",
            "role": "TECHNICIAN",
        },
    )

    assert response.status_code == 201
    assert response.json()["user"]["id"] == str(new_user_id)
    assert response.json()["user"]["role"] == "TECHNICIAN"
    assert "hashed_password" not in response.json()["user"]
    inserted_user = database.users.insert_one.call_args.args[0]
    assert inserted_user["email"] == "tech@example.com"
    assert inserted_user["hashed_password"] != "secure-password-123"


def test_user_management_is_admin_only(client: TestClient):
    headers, _ = _authorize(client, "EMPLOYEE")

    response = client.get("/api/v1/users/", headers=headers)

    assert response.status_code == 403
    client.app.state.database.users.find.assert_not_called()


def test_ticket_comments_require_access_to_parent_ticket(
    client: TestClient,
):
    database = client.app.state.database
    headers, _ = _authorize(client, "EMPLOYEE")
    ticket_id = ObjectId()
    database.tickets.find_one.return_value = {
        "_id": ticket_id,
        "reported_by": str(ObjectId()),
        "assigned_to": None,
    }

    response = client.post(
        f"/api/v1/tickets/{ticket_id}/comments",
        headers=headers,
        json={"message": "Please provide an update"},
    )

    assert response.status_code == 403
    database.comments.insert_one.assert_not_called()
    database.audit_logs.insert_one.assert_not_called()


def test_ticket_owner_can_add_comment_and_notify_assignee(
    client: TestClient,
):
    database = client.app.state.database
    headers, user_id = _authorize(client, "EMPLOYEE")
    ticket_id = ObjectId()
    technician_id = ObjectId()
    comment_id = ObjectId()
    database.tickets.find_one.return_value = {
        "_id": ticket_id,
        "reported_by": str(user_id),
        "assigned_to": str(technician_id),
    }
    database.comments.insert_one.return_value.inserted_id = comment_id

    response = client.post(
        f"/api/v1/tickets/{ticket_id}/comments",
        headers=headers,
        json={"message": "Here is more information"},
    )

    assert response.status_code == 201
    assert response.json()["comment"]["id"] == str(comment_id)
    assert response.json()["comment"]["user_id"] == str(user_id)
    assert database.notifications.insert_one.call_args.args[0]["user_id"] == str(
        technician_id
    )
    assert (
        database.audit_logs.insert_one.call_args.args[0]["action"] == "COMMENT_CREATED"
    )


def test_report_rejects_reversed_date_range(client: TestClient):
    headers, _ = _authorize(client, "ADMIN")

    response = client.get(
        "/api/v1/reports/tickets"
        "?date_from=2025-02-02T00:00:00Z&date_to=2025-02-01T00:00:00Z",
        headers=headers,
    )

    assert response.status_code == 422
    client.app.state.database.tickets.aggregate.assert_not_called()


def test_admin_ticket_report_applies_filters_and_groups_results(
    client: TestClient,
):
    database = client.app.state.database
    headers, _ = _authorize(client, "ADMIN")
    ticket_id = ObjectId()
    database.tickets.find.return_value.sort.return_value.skip.return_value.limit.return_value = [
        {"_id": ticket_id, "status": "OPEN"}
    ]
    database.tickets.count_documents.return_value = 1
    database.tickets.aggregate.side_effect = [
        [{"_id": "OPEN", "count": 1}],
        [{"_id": "HIGH", "count": 1}],
        [{"_id": "HARDWARE", "count": 1}],
    ]

    response = client.get(
        "/api/v1/reports/tickets?status=OPEN&priority=HIGH&category=HARDWARE",
        headers=headers,
    )

    assert response.status_code == 200
    report = response.json()
    assert report["total"] == 1
    assert report["tickets"][0]["id"] == str(ticket_id)
    assert report["tickets_by_status"] == {"OPEN": 1}
    database.tickets.find.assert_called_once_with(
        {"status": "OPEN", "priority": "HIGH", "category": "HARDWARE"}
    )


def test_user_notifications_are_scoped_to_authenticated_user(
    client: TestClient,
):
    database = client.app.state.database
    headers, user_id = _authorize(client, "EMPLOYEE")
    notification_id = ObjectId()
    database.notifications.find.return_value.sort.return_value.skip.return_value.limit.return_value = [
        {
            "_id": notification_id,
            "user_id": str(user_id),
            "status": "PENDING",
        }
    ]

    response = client.get("/api/v1/notifications/me", headers=headers)

    assert response.status_code == 200
    assert response.json()["notifications"][0]["id"] == str(notification_id)
    database.notifications.find.assert_called_once_with({"user_id": str(user_id)})


def test_audit_log_listing_is_admin_only(client: TestClient):
    database = client.app.state.database
    headers, _ = _authorize(client, "ADMIN")
    audit_id = ObjectId()
    database.audit_logs.find.return_value.sort.return_value.skip.return_value.limit.return_value = [
        {"_id": audit_id, "action": "TICKET_CREATED"}
    ]

    response = client.get("/api/v1/audit-logs/", headers=headers)

    assert response.status_code == 200
    assert response.json()["logs"][0]["id"] == str(audit_id)


def test_notification_retry_only_accepts_failed_notifications(
    client: TestClient,
):
    database = client.app.state.database
    headers, _ = _authorize(client, "ADMIN")
    notification_id = ObjectId()
    database.notifications.find_one.return_value = {
        "_id": notification_id,
        "status": "SENT",
    }

    response = client.post(
        f"/api/v1/notifications/{notification_id}/retry",
        headers=headers,
    )

    assert response.status_code == 409
    database.notifications.update_one.assert_not_called()


def test_admin_can_requeue_failed_notification(client: TestClient):
    database = client.app.state.database
    headers, _ = _authorize(client, "ADMIN")
    notification_id = ObjectId()
    database.notifications.find_one.side_effect = [
        {"_id": notification_id, "status": "FAILED"},
        {"_id": notification_id, "status": "PENDING"},
    ]
    database.notifications.update_one.return_value.matched_count = 1

    response = client.post(
        f"/api/v1/notifications/{notification_id}/retry",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["notification"]["status"] == "PENDING"
    database.notifications.update_one.assert_called_once()


def test_admin_dashboard_reports_key_counts(client: TestClient):
    headers, _ = _authorize(client, "ADMIN")
    database = client.app.state.database
    database.tickets.count_documents.return_value = 7
    database.users.count_documents.return_value = 4

    response = client.get("/api/v1/dashboard/summary", headers=headers)

    assert response.status_code == 200
    assert response.json()["total_tickets"] == 7
    assert response.json()["tickets_by_status"]["OPEN"] == 7
    assert response.json()["active_users"] == 4
    assert response.json()["technicians"] == 4
