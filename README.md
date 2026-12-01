# HelpDeskPro Backend

## Create local administrator and technician accounts

Start MongoDB and configure `.env`, then run:

```powershell
python -m app.scripts.seed_users
```

The script prompts for account details and passwords without echoing passwords.
It creates an administrator and a technician only if their email addresses do
not already exist; it does not change existing accounts.

## Login endpoints

- `POST /api/v1/auth/login` is for Employee and Technician accounts.
- `POST /api/v1/auth/admin/login` is for Admin accounts only.
- `POST /api/v1/auth/register` always creates an Employee; clients cannot
  assign their own role.

Use the returned `access_token` as a Bearer token for protected endpoints.

Admins can assign a ticket to any active Technician. A Technician can assign
it only to themselves:

```http
PATCH /api/v1/tickets/{ticket_id}/assign
Authorization: Bearer <access_token>
Content-Type: application/json

{"technician_id": "<technician_user_id>"}
```

The ticket ID belongs in the URL path; the request body contains only the
technician ID.

## Business APIs

All IDs below are MongoDB ObjectId strings. Endpoints marked Admin require an
Admin Bearer token.

- `POST /api/v1/users/` (Admin) creates an account. Its JSON body contains
  `full_name`, `email`, `password`, `department`, and `role`
  (`EMPLOYEE`, `TECHNICIAN`, or `ADMIN`). User listing, profile updates, and
  deactivation are also available under `/api/v1/users/`.
- `GET /api/v1/tickets/{ticket_id}/comments` and
  `POST /api/v1/tickets/{ticket_id}/comments` require access to the parent
  ticket. The POST body is `{"message": "..."}`.
- `GET /api/v1/notifications/me` lists the authenticated user's notifications.
  `POST /api/v1/notifications/{notification_id}/retry` (Admin) returns a
  failed notification to `PENDING`.
- `GET /api/v1/dashboard/summary`, `GET /api/v1/reports/tickets`, and
  `GET /api/v1/audit-logs/` are Admin-only. Ticket reports accept optional
  `date_from`, `date_to`, `status`, `priority`, `category`, `skip`, and
  `limit` query parameters.

Notifications are currently stored in MongoDB with a `PENDING` status; a
delivery worker must process them. Audit records are append-only through the
API and are generated for ticket and user-management actions.