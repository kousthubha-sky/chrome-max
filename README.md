# LeakHunt

A digital forensic system that finds and investigates data leaks at a fictional paper company (Dunder Mifflin).

This repo is the shared base our team of four branches from.

Stack: Python FastAPI + SQLModel backend (SQLite by default, Neon Postgres through `DATABASE_URL`), React (Vite) frontend.

The full data, API and detection-rule contract is in `CLAUDE.md`.
Ready-to-paste prompts for the open work are in `TEAM_PROMPTS.md`.
To understand how the whole system fits together, read `docs/SYSTEM_REVIEW.md`.
To rehearse the demo and the judges' questions, use `docs/STUDY_GUIDE.md`.

## Status

Done:

- Scaffold: FastAPI backend with all routes, React page that lists alerts and employees.
- Team contract: models, API shapes, hash chain and the four detection rules, written down in `CLAUDE.md`.
- Engine: SHA-256 evidence chain with tamper detection, four pluggable leak rules, `POST /scan` and `GET /evidence/verify`.
- Seed data: 12 Office employees, two weeks of events (297, including 24 received emails), a red herring (Dwight), three planted leaks (Jim, Ryan, Kevin) and three planted phishing incidents, all hashed into the chain.
- Fingerprint: `make_copy` and `identify` trace a leaked document to one employee, even after copy-paste.
- Dashboard: alerts sorted by score, a timeline around the selected alert, a file-drop panel for the fingerprint, a verify evidence button and a scan button, with a mock mode for working without the backend.
- Checkpoint 2, phishing and impersonation: six rules (name spoofing, lookalike domains, reply-to mismatch, deceptive links, urgent requests, risky attachments), email content sealed into the evidence chain, `GET /emails/{event_id}`, and an email viewer in the dashboard that highlights what was flagged.
- Tests: 115 backend tests (`python -m pytest`) and 11 frontend unit tests (`npm test`).

Next:

1. Look at the dashboard in a browser and polish it.
   It has been linted, built and unit tested, but not yet viewed.
2. Wrap-up: run the whole thing end to end, keep everything pushed to GitHub, and share the repo with the coordinators through the form.
3. Prepare the Checkpoint 2 presentation and live demo for the judges.
   `docs/STUDY_GUIDE.md` has a timed demo script and mock questions.

## Run the backend

Requires Python 3.11 or newer.
Run from the repo root in PowerShell.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

The API is now on http://localhost:8000 and the interactive docs are on http://localhost:8000/docs.
If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process Bypass` first.

On startup the tables are created and seeded with 12 employees and 297 events (24 of them received emails).
The SQLite file is `backend/leakhunt.db` and it is git-ignored.
The seed only runs on an empty database, so if you have an older `leakhunt.db` from an earlier version, stop the server and delete that file to reseed.

## Use Neon (Postgres) instead of SQLite

SQLite is the default and needs no setup.
To use a Neon database instead:

1. In the Neon console open your project, click Connect, and copy the connection string.
2. Copy `backend/.env.example` to `backend/.env` and paste the string as the value of `DATABASE_URL`.
3. Restart `uvicorn main:app --reload`.
   The tables are created and seeded on the first start.

```powershell
Copy-Item backend\.env.example backend\.env
```

Notes:

- `backend/.env` is git-ignored.
  Never commit the connection string or paste it into chat, because it contains the database password.
- Everyone who uses the same Neon database shares one set of data.
  A scan replaces the alerts for all of us.
- The seed only runs on an empty database.
  To reseed, run `DROP TABLE alert, email, event, employee;` in the Neon SQL Editor and restart the backend.
- Tables are created once and never migrated, so a change to `models.py` needs the same drop and reseed.
- Neon pauses idle databases, so the first request after a quiet spell can take a second or two.
- The tests always use an in-memory SQLite database and never touch Neon.

## Run the backend tests

From the `backend` folder, with the virtual environment active:

```powershell
python -m pytest
```

The tests use an in-memory database, so they never touch `leakhunt.db`.

## Run the frontend

Requires Node 20 or newer.
Run from the repo root, in a second terminal.

```powershell
cd frontend
npm install
npm run dev
```

The page is on http://localhost:5173 and talks to the API on http://localhost:8000.
Start the backend first.
Alerts stay empty until you click Run scan (which calls `POST /scan`).
To work without the backend, see the mock mode in `frontend/README.md`.

## API

| Route | What it does | Status |
| --- | --- | --- |
| `GET /employees` | All employees | Done |
| `GET /alerts` | All alerts, highest score first | Done |
| `GET /employees/{id}/timeline` | One employee's events, oldest first (404 if unknown) | Done |
| `POST /scan` | Runs `run_rules` over all events and replaces the stored alerts | Done |
| `POST /fingerprint/identify` | Upload a leaked file, get `{employee_id, confidence}` | Done |
| `GET /emails/{event_id}` | The content of a received email (404 if the event has none) | Done |
| `GET /evidence/verify` | Checks the event hash chain and every received email, returns `{ok, first_broken_event_id, events}` | Done |

## Data contract

The tables live in `backend/models.py`: `Employee`, `Event` and `Alert`.
Event timestamps must be timezone-aware (UTC), because SQLModel rejects naive datetimes.
Event `meta` is a JSON string holding `size`, `ip`, `device`, `domain` or, for received emails, `content_sha256`.
Every event is chained: `prev_hash` is the previous event's `hash`, and the first event uses `GENESIS_HASH` from `backend/engine/chain.py`.

## Who owns which files

Only edit files you own.
If you need a change in someone else's file, ask them or open a small PR.

| Owner | Files |
| --- | --- |
| Teammate 1 (repo owner) | `backend/main.py`, `backend/engine/rules.py`, `backend/engine/chain.py` |
| Teammate 2 | `backend/data/seed.py`, `backend/engine/fingerprint.py` |
| Teammate 3 | `frontend/` |
| Teammate 4 | No files assigned yet. Takes a slice of the open work in Status above. |

Shared files (`backend/models.py`, `backend/db.py`, `backend/requirements.txt`, `.gitignore`, this README) need agreement from all four of us before they change.
`models.py` especially, because every other file depends on it.
