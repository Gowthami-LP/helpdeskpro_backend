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

## Run with Docker Compose

Create a local `.env` from `.env.example` and replace the JWT secret with a
secure generated value. The `.env` file is ignored by Git and excluded from
the Docker build context.

```powershell
docker compose up --build
```

The API is available at `http://localhost:8000` and its documentation at
`http://localhost:8000/docs`. MongoDB is reachable by the API on the private
Compose network at `mongodb:27017` and is not published to a host port. To open
a Mongo shell, run `docker compose exec mongodb mongosh`. Stop the services
with `docker compose down`; the MongoDB volume is retained.

## GitHub Actions CI/CD

The workflow in `.github/workflows/ci-cd.yml` runs tests, Ruff, Bandit,
`pip-audit`, and a Docker build on branch pushes and pull requests targeting
`master`.
Pushes to `master` and version tags beginning with `v` also publish the image
to GitHub Container Registry (`ghcr.io`). This publishes the container image;
deploying it to a running host requires a separate deployment target and
credentials.