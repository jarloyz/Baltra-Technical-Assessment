# WhatsApp Chatbot with Message Scheduling UI

This project implements a WhatsApp chatbot with a web-based scheduling interface, allowing users to schedule messages to be sent to specific WhatsApp numbers at a specific date and time.

## Technologies Used

**Backend (Python):**
*   FastAPI
*   SQLAlchemy (for ORM)
*   APScheduler (with SQLAlchemyJobStore for persistence)
*   PostgreSQL (database)
*   WhatsApp Cloud API (for sending messages)

**Frontend (React):**
*   Vite (build tool)
*   React (JavaScript library)
*   Tailwind CSS (for styling)

**Containerization:**
*   Docker
*   Docker Compose

## Project Structure

```
baltra-whatsapp-scheduler/
  backend/
    app/
      __init__.py
      main.py
      deps.py
      config.py
      db.py
      models.py
      schemas.py
      whatsapp.py
      scheduler.py
      routes/
        __init__.py
        groups.py
        contacts.py
        schedules.py
        webhook.py
    worker.py
    alembic/ (for migrations, not fully implemented in this example)
    requirements.txt
    Dockerfile
  frontend/
    src/...
    index.html
    package.json
    Dockerfile
  docker-compose.yml
  .env
  README.md
```

## Setup and Running the Application

### Prerequisites

*   Docker and Docker Compose installed on your system.
*   A WhatsApp Business Account with access to the WhatsApp Cloud API. You will need a `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, and `WA_VERIFY_TOKEN` (para el webhook).

### 1. Environment Variables

Create a `.env` file in the root directory of the project (`baltra-whatsapp-scheduler/`) and add the following environment variables. Replace the placeholder values with your actual WhatsApp Cloud API credentials.

```
# WhatsApp Cloud API
WA_ACCESS_TOKEN=<your_whatsapp_access_token>
WA_PHONE_NUMBER_ID=<your_whatsapp_phone_number_id>
WA_VERIFY_TOKEN=<your_webhook_verify_token>

# DB
DATABASE_URL=postgresql+psycopg2://postgres:postgres@db:5432/baltra

# App
APP_HOST=0.0.0.0
APP_PORT=8000
TZ=UTC

# Frontend
VITE_API_URL=http://localhost:8000
```

Additional messaging configuration (optional):

```
# Messaging (choose text or template)
WHATSAPP_DEFAULT_TYPE=template
WHATSAPP_TEMPLATE_NAME=hello_world
WHATSAPP_TEMPLATE_LANGUAGE=en_US
```

### 2. Build and Run with Docker Compose

Navigate to the root directory of the project in your terminal:

```bash
cd /path/to/baltra-whatsapp-scheduler
```

Build the Docker images (this might take a few minutes the first time):

```bash
docker-compose build
```

Start all the services (database, backend API, scheduler worker, and frontend):

```bash
docker-compose up
```

To run services in detached mode (in the background):

```bash
docker-compose up -d
```

### Accessing the Application

*   **FastAPI Backend API:** `http://localhost:8000`
    *   API Documentation (Swagger UI): `http://localhost:8000/docs`
*   **React Frontend UI:** `http://localhost:3001`

### Important Notes

*   **WhatsApp Cloud API Credentials:** Ensure you have correctly set `WA_ACCESS_TOKEN` and `WA_PHONE_NUMBER_ID` in your `.env` file.
*   **Database Migrations:** For simplicity in this technical test, database tables are created automatically on application startup using `Base.metadata.create_all()`. In a production environment, you would typically use a dedicated migration tool like Alembic.
*   **Timezones:** The frontend sends scheduled times in local time, which the backend converts and stores as UTC. The APScheduler worker then uses these UTC times for scheduling.
*   **Webhook:** Expose the API publicly (e.g., ngrok) and set `WA_VERIFY_TOKEN`. Verify via `GET /api/webhook/whatsapp` using Meta's challenge.

### Webhook verification example (GET)

With your public URL (e.g., `https://<ngrok-domain>`), Meta will issue a GET to your verification endpoint. You can test it manually:

```bash
curl "http://localhost:8000/api/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=$WA_VERIFY_TOKEN&hub.challenge=123456"
# Expected response: 123456
```

## Demo Steps

Follow these steps to run a quick end‑to‑end demo locally.

1) Start services

```bash
docker compose up -d --build
```

2) Seed demo data (contacts and groups)

```bash
curl -X POST http://localhost:8000/api/seed
```

3) Create a scheduled message (2 minutes in the future)

```bash
# Linux
NOW=$(date -u -d '+2 minutes' --iso-8601=seconds)
# macOS alternative
# NOW=$(date -u -v+2M '+%Y-%m-%dT%H:%M:%SZ')

curl -sS -X POST http://localhost:8000/api/schedules \
  -H 'Content-Type: application/json' \
  -d '{
    "content": "Hello from demo",
    "send_at_local": "'"$NOW"'",
    "timezone": "UTC",
    "group_ids": [1]
  }'
```

4) Check scheduled messages and recipients

```bash
curl http://localhost:8000/api/schedules | jq .
```

5) Observe the worker logs (sending occurs at the scheduled time)

```bash
docker compose logs -f worker
```

6) Simulate a webhook status update (optional)

If you have a `wa_message_id` (from your logs or Meta), you can simulate a status callback:

```bash
WA_MSG_ID="REPLACE_WITH_WA_MESSAGE_ID"
RECIPIENT="+15550000001" # example E.164 number

curl -sS -X POST http://localhost:8000/api/webhook/whatsapp \
  -H 'Content-Type: application/json' \
  -d '{
    "object": "whatsapp_business_account",
    "entry": [{
      "id": "demo",
      "changes": [{
        "field": "messages",
        "value": {
          "messaging_product": "whatsapp",
          "statuses": [{
            "id": "'"$WA_MSG_ID"'",
            "status": "delivered",
            "timestamp": "1700000000",
            "recipient_id": "'"$RECIPIENT"'"
          }]
        }
      }]
    }]
  }'
```

7) Frontend

- Open the UI at `http://localhost:3001` to create schedules and view status.

8) Webhook over the internet (for real Meta callbacks)

- Expose the API: `ngrok http 8000`
- Set the callback URL in Meta to `https://<your-ngrok-domain>/api/webhook/whatsapp` and use your `WA_VERIFY_TOKEN`.
- Trigger a real send; Meta will call your webhook and statuses will update accordingly.

## Architecture

High‑level components and data flow:

```
[ React UI ]  ->  [ FastAPI (API) ]  ->  [ PostgreSQL ]
                    |        ^
                    v        |
               [ APScheduler Worker ]
                    |
                    v
         [ WhatsApp Cloud API ]  <‑‑‑‑‑  [ Webhook callbacks ]
```

- API exposes CRUD for contacts/groups and scheduling endpoints.
- Worker runs APScheduler with a SQL job store and executes sends at `send_at_utc`.
- WhatsApp Cloud API sends status callbacks to the webhook which update recipients and aggregate status.

## Data Models (summary)

- Contact: `id`, `name`, `phone_e164`, `created_at`
- Group: `id`, `name`, `created_at`, many‑to‑many with contacts (table `group_contacts`)
- ScheduledMessage: `id`, `content`, `send_at_utc`, `status` (scheduled/sent/failed), `created_at`
- ScheduledMessageRecipient: `id`, `scheduled_message_id`, `contact_id`, `wa_message_id?`, `status` (pending/sent/delivered/read/failed), `last_error?`, `created_at`

## Timezones

The frontend tries to load timezone names from Day.js. If not available, it falls back to a curated list (including your local guess). Backend stores and schedules everything in UTC.

## Scheduling Rationale

Why APScheduler with SQL JobStore?

- Lightweight: For one‑off, time‑based jobs (send at a specific UTC time) APScheduler is simpler than a full queue (Celery/Redis).
- Persistence: The SQLAlchemyJobStore persists jobs in Postgres, so schedules survive restarts and deploys.
- Misfires and coalescing: We configure `misfire_grace_time=300` and `coalesce=true` to handle brief downtime without double‑sending.
- Separation of concerns: a dedicated worker runs the scheduler; the API does not start it (avoids duplicates).

## Alembic (Migrations)

This demo auto‑creates tables on startup via `Base.metadata.create_all()`. For production, prefer Alembic migrations.

Quickstart:

```bash
# From project root
docker compose exec api bash

# Inside the container
alembic upgrade head

# Create a new revision from current models (example)
alembic revision --autogenerate -m "sync models"
alembic upgrade head
```

Ensure `DATABASE_URL` points to the target DB.

## Testing

Docker (recommended):

```bash
docker compose build api
docker compose up -d api
docker compose exec -T api pytest -q
```

Local (without Docker):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

## Troubleshooting

- UI port in use: The UI runs on http://localhost:3001 (mapped to container port 80).
- Missing tokens: Set `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, `WA_VERIFY_TOKEN` in `.env` and restart api/worker.
- Timezone list empty: The UI falls back to a curated list; you can use `UTC` safely.
- Compose warning: `version` key removed; `docker compose` no longer warns.
- Migrations: If you switch to Alembic, run `alembic upgrade head` instead of relying on `create_all`.

## Security Notes

- Do not commit real WhatsApp tokens; rotate regularly.
- Consider adding CORS restrictions, auth, and rate limiting for production.
- Separation of concerns: A dedicated worker process runs the scheduler, avoiding duplicate execution in the API and keeping send logic isolated.

## Recent Updates

- Phone normalization: API accepts `+` in input but stores digits only (10–15). Outgoing WhatsApp `to` uses digits only for text and template.
- Contacts update endpoints:
  - `PUT /api/contacts/{id}` replaces name and phone (normalized; unique).
  - `PATCH /api/contacts/{id}` partial update via JSON body.
- Jobs admin endpoints (for operators):
  - `DELETE /api/jobs/{scheduled_message_id}` cancels all pending recipients of a message.
  - `POST /api/jobs/{scheduled_message_id}/reschedule` with `send_at_utc` or `send_at_local`+`timezone`.
  - `POST /api/jobs/{scheduled_message_id}/send_now` enqueues immediate send (UI button removed in client mode).
- Logs endpoint: `GET /api/logs?source=worker&lines=N` (or `source=api`) to view recent logs without entering containers.

## Alembic (Migrations)

This demo auto‑creates tables on startup via `Base.metadata.create_all()`. For production, prefer Alembic migrations.

Quickstart with Alembic in this repo:

```bash
# From the project root
docker compose exec api bash

# Inside the container
alembic upgrade head

# To create a new revision from current models (example)
alembic revision --autogenerate -m "your message"
alembic upgrade head
```

Note: Ensure `DATABASE_URL` points to your target DB when running Alembic.
