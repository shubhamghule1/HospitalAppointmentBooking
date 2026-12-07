# Appointment booking Demo

https://github.com/user-attachments/assets/9f51f0d5-4bec-48e5-855c-54aa27d12288


## How double booking is prevented

PostgreSQL makes competing requests take turns on the same slot. The row lock controls who can claim it, the unique index enforces one active booking per slot, and the payment check prevents an expired booking from being confirmed after the slot is reassigned.

When a patient calls `POST /slots/{slot_id}/bookings`, the backend locks the appointment slot row in PostgreSQL with `SELECT ... FOR UPDATE`. The lock stays in place until the transaction finishes. If two patients claim the same slot at the same time, the first request to acquire the lock creates the hold and returns `201 Created`. The second waits, then sees the active hold and returns `409 Conflict`. This works across API instances because they share the same database. [Slot claim code](backend/services/slots.py#L47)

The `uq_bookings_active_slot` partial unique index enforces at most one `HELD` or `CONFIRMED` booking per slot. If a patient claims a slot with an expired hold, the backend marks the old booking `EXPIRED` before inserting the new hold in the same transaction. [Database index](migrations/versions/0001_booking_schema.py#L52)

After the payment gateway responds, the backend locks the slot again and checks that the hold is still valid and belongs to the booking being paid for. A late payment therefore cannot confirm a slot that has been reassigned. [Payment finalization](backend/services/bookings.py#L65)

The concurrency test sends simultaneous claims through two API instances and asserts that one returns `201` and the other returns `409`. [Concurrency test](tests/test_slots_api.py#L74)

# Appointment booking backend

## Step 1 checkpoint

Use Python 3.13 and uv. These commands use a dedicated environment.

```sh
export UV_PROJECT_ENVIRONMENT=.venv-booking
uv sync --locked --python 3.13
uv run --locked python -m pytest -q
uv run --locked mypy
uv run --locked uvicorn backend.main:app
```

With the server running, `curl -fsS http://127.0.0.1:8000/health` should return
`{"status":"ok"}`. The health endpoint checks that the API is running.

## Local PostgreSQL

With the PostgreSQL command-line tools on your PATH, initialize a dedicated development cluster once, then start it and create the database.

```sh
initdb -D .postgres-booking -A trust -U booking_dev
pg_ctl -D .postgres-booking -o "-h 127.0.0.1 -p 55432" -l .postgres-booking/server.log start
createdb -h 127.0.0.1 -p 55432 -U booking_dev appointment_booking
export DATABASE_URL=postgresql+psycopg://booking_dev@127.0.0.1:55432/appointment_booking
```

Use `SLOT_HOLD_SECONDS` to override the 300-second default.
Stop the local cluster with `pg_ctl -D .postgres-booking stop`.

## Step 2 checkpoint

Run these commands against a disposable local PostgreSQL database after setting `DATABASE_URL` as described above.

```sh
export UV_PROJECT_ENVIRONMENT=.venv-booking
uv run --locked alembic upgrade head
uv run --locked alembic check
uv run --locked python -m backend.seed
uv run --locked python -m backend.seed
TEST_DATABASE_URL="$DATABASE_URL" uv run --locked python -m pytest -q
uv run --locked mypy
```

On a fresh database, the seed inserts 42 future slots for two demo providers.
A second run on the same clinic day inserts zero. The PostgreSQL tests check
the schema, seed data, hold fields, and active-booking uniqueness.

### MVC structure

`backend/models.py` defines the persistence models. Later steps will add FastAPI
controllers, services for booking rules, and Pydantic response models for the JSON
representation. The React phase will keep API data, interaction logic, and view
components separate.

## Step 3 checkpoint

Start PostgreSQL, apply the migration, and seed the database using the Step 2
commands. Then run the API with `uv run --locked uvicorn backend.main:app`.

```sh
curl -fsS 'http://127.0.0.1:8000/slots?provider_id=provider-1'
curl -i -X POST "http://127.0.0.1:8000/slots/$SLOT_ID/bookings"
```

Set `SLOT_ID` to an ID returned by the first command. The first claim returns
`201` with a booking ID and `hold_expires_at`. Repeat the claim before expiry
to see `409`. The slot is hidden from availability while held and becomes
visible again after expiry. Use the optional `date=YYYY-MM-DD` query parameter
to inspect one clinic-local day. Without a date, the list covers today and the
next 13 clinic days.

Run the PostgreSQL checkpoint with
`TEST_DATABASE_URL="$DATABASE_URL" uv run --locked python -m pytest -q`
against a disposable migrated and seeded database. It covers concurrent claims
through two app instances and reclaiming an expired hold. Run
`uv run --locked mypy` for the static type check.

The slots controller maps HTTP requests and errors. The booking service owns
availability rules and the claim transaction. SQLAlchemy models represent
stored data, and Pydantic views define the returned JSON.

## Step 4 checkpoint

Hold a slot using Step 3, then set `BOOKING_ID` to the returned booking ID.

```sh
curl -i "http://127.0.0.1:8000/bookings/$BOOKING_ID"
curl -i -X POST "http://127.0.0.1:8000/bookings/$BOOKING_ID/payment" \
  -H 'Content-Type: application/json' \
  -d '{"payment_token":"mock-success"}'
```

The lookup initially returns `HELD` with its deadline. Payment returns
`CONFIRMED` for `mock-success` or `CANCELLED` for `mock-failure`.
A failed payment cancels the booking and releases the slot for another claim.
Use a different held slot to exercise failure. Repeating a completed payment
returns the stored result. An expired hold returns `EXPIRED` on lookup and
`409` on payment. The mock gateway performs no financial transaction.

Run the PostgreSQL checkpoint against a disposable migrated and seeded database
with `TEST_DATABASE_URL="$DATABASE_URL" uv run --locked python -m pytest -q`
and run `uv run --locked mypy`.

## Steps 5 and 6 checkpoint

The API starts an expired-hold cleanup job when a database is configured.
`HOLD_CLEANUP_INTERVAL_SECONDS` defaults to 30 seconds and can be overridden at
startup. Each sweep handles up to 100 holds, skipping rows another transaction
has locked. Availability and booking eligibility use the hold deadline directly.

For a quick manual test, restart Uvicorn with `SLOT_HOLD_SECONDS=5` and
`HOLD_CLEANUP_INTERVAL_SECONDS=1`. Hold a future slot, wait for the deadline,
and check that the booking reports `EXPIRED` and the slot is available again.

Before React integration, run the following against a disposable PostgreSQL
database after setting `DATABASE_URL` and using the development environment
from Step 1.

```sh
uv run --locked alembic upgrade head
uv run --locked alembic check
uv run --locked python -m backend.seed
TEST_DATABASE_URL="$DATABASE_URL" uv run --locked python -m pytest -q
uv run --locked mypy
```

The full test suite covers concurrent claims, cleanup, hold reassignment, late
payment, retries, ownership, and the JSON fields exposed in OpenAPI.

## React frontend checkpoint

Start PostgreSQL and FastAPI with the database settings above. From a separate
terminal at the repository root:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open http://localhost:5173. Vite forwards same-origin requests under `/api`
to FastAPI at `http://127.0.0.1:8000`. Set `BOOKING_API_TARGET` before starting
Vite to use a different backend. A production host should serve the built
frontend and forward `/api` to FastAPI with the prefix stripped.

```sh
npm --prefix frontend run build
```

The frontend follows MVC boundaries under `frontend/src`. The `models` folder
defines types, clinic time formatting, and the API client. The `controllers`
folder owns the booking workflow, countdown, and request lifecycle. The `views`
folder renders filters, availability, and the booking panel. The browser stores
only the current booking ID in session storage for reload recovery. Booking
status, payment outcomes, and hold deadlines come from FastAPI.

For a manual checkpoint, filter by provider and date, hold an appointment,
reload to check recovery, and confirm with mock payment. Repeat with a different
slot to simulate payment failure. Let another hold expire to check that the
booking status updates and the slot returns to availability.
