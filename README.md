# Form & Force

Single-owner gym management and notification automation. The owner manages members, memberships, payments, attendance, reports, and the gym profile from a React and TypeScript dashboard. FastAPI and SQLAlchemy persist data in PostgreSQL. A separate APScheduler worker runs the notification queue using Asia/Kolkata time.

## Run the demo with Docker Compose

Copy `.env.example` to `.env`, then run these commands from the project root.

```sh
docker compose up --build -d
docker compose exec api python -m app.seed
```

Open http://localhost:8080. In demo mode the app opens the seeded owner workspace. To sign in manually, use `owner@formforce.demo` and `DemoStudio2026!`. Demo messages are recorded as **Simulated** and never sent to a real recipient.

## Run locally on Windows

Use Python 3.12 or newer, Node.js 22 or newer, and a running PostgreSQL instance. Create a database and database user, give the user ownership of the database, and set `DATABASE_URL` in `.env`.

From the project root, install dependencies and create the schema.

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Set-Location backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m app.seed
```

Start these three processes in separate terminals.

| Terminal | Directory | Command |
| --- | --- | --- |
| API | `backend` | `..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000` |
| Worker | `backend` | `..\.venv\Scripts\python.exe -m app.worker` |
| Web | `frontend` | `npm ci`, then `npm run dev` |

Open http://localhost:5173. The Vite server forwards `/api` to the local FastAPI process.

## Configure a live gym

1. Use a fresh database for the live gym. Set `DEMO_MODE=false` and generate a unique random `JWT_SECRET` of at least 32 characters. Set `CORS_ORIGINS` for your dashboard origin and serve the application over HTTPS.
2. Set `BOOTSTRAP_OWNER_EMAIL`, `BOOTSTRAP_OWNER_PASSWORD`, and optionally `BOOTSTRAP_OWNER_NAME` and `BOOTSTRAP_GYM_NAME` in the environment of the bootstrap command. Run `python -m app.seed --bootstrap-owner` from the backend directory after migrations. With Compose, pass the bootstrap variables to `docker compose exec` using its `-e` flags and run the same Python command. Remove the bootstrap password from the environment afterward.
3. Configure providers through server environment variables. Enter approved template names, languages and variable mappings in **Automation center → Message templates**. Enable channels only after collecting and recording member consent. Include the country code in the mobile and WhatsApp numbers.
4. Review reminder offsets and sending time in **Automation center**. Preview a message against a consenting test recipient, then queue it and inspect **Notification history**.

PostgreSQL enforces a singleton gym and owner. Member records carry contact details and consent. They have no authentication credentials. Deleting a member archives the profile and revokes consent while preserving payment and visit history.

### Notification providers

- **WhatsApp** uses Meta's Cloud API and sends approved templates. Set `WHATSAPP_API_VERSION`, `WHATSAPP_PHONE_ID`, and `WHATSAPP_TOKEN`. Configure the public HTTPS callback at `/api/webhooks/whatsapp` with `WHATSAPP_VERIFY_TOKEN` and set `WHATSAPP_APP_SECRET` to verify status signatures. List template body variables in approved positional order. The preview displays the saved local text and the live provider renders the approved template. [Meta WhatsApp Cloud API](https://developers.facebook.com/docs/whatsapp/cloud-api/)
- **SMS** uses an MSG91 approved flow. Set `MSG91_KEY`, save the flow ID on each SMS template, and map flow variables with entries such as `VAR1=member_name, VAR2=expiry_date`. If enabled, SMS fallback also requires SMS consent and a matching template. MSG91 acceptance is recorded from the API response. [MSG91 SMS documentation](https://docs.msg91.com/sms)
- **Email** uses SMTP over STARTTLS. Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, and any required credentials. SMTP acceptance is recorded when the server accepts the message.

### Scheduling and recovery

The worker stores its APScheduler job in PostgreSQL and scans once per local day after the configured send time. Job definitions, queued messages and attempt history persist when the API, dashboard or worker restarts. If the worker restarts later the same day, it scans that day's rules. Prior days' reminder windows are skipped to avoid sending outdated reminders.

A database constraint deduplicates each scheduled event and channel. Before dispatch, the worker rechecks member consent, outstanding fees and membership validity. Temporary provider failures retry with backoff. When acceptance is ambiguous, the message is labeled **Uncertain** for review, avoiding an automatic resend that could duplicate a delivery. Delivery callbacks update WhatsApp delivery and read states. Keep one worker process running. PostgreSQL rejects another scheduler for the same database while the advisory lock is held.

### Backups

Schedule encrypted PostgreSQL backups with `pg_dump --format=custom`, retain them off-host, and test restores on a separate database. Keep provider credentials and the JWT secret in independently managed secrets. Monitor API health at `/api/health`, worker logs, and failed or uncertain messages.

## Verify

From `backend`, run `python -m pytest -q`. Tests use a temporary SQLite database by default. To exercise PostgreSQL constraints and concurrency, set `TEST_DATABASE_URL` to a PostgreSQL database whose test user can create schemas. Each test uses and removes a separate schema.

From `frontend`, run `npm ci` and `npm run build` to check types and build production assets.
