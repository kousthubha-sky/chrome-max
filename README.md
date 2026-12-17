# LeakHunt

A digital forensic system that finds and investigates data leaks at a fictional paper company (Dunder Mifflin).

This repo is the shared base our team of four branches from.

Stack: Python FastAPI + SQLModel + SQLite backend, React (Vite) frontend.

The full data, API and detection-rule contract is in `CLAUDE.md`.
Ready-to-paste prompts for the open work are in `TEAM_PROMPTS.md`.

## Status

Done:

- Scaffold: FastAPI backend with all routes, React page that lists alerts and employees.
- Team contract: models, API shapes, hash chain and the four detection rules, written down in `CLAUDE.md`.
- Engine: SHA-256 evidence chain with tamper detection, four pluggable rules, `POST /scan`, `GET /evidence/verify`, and 23 backend tests.

Next (Checkpoint 1):

1. Seed data in `backend/data/seed.py`: 12 Office employees, two weeks of events, three planted leaks the rules can catch, all hashed into the chain.
2. Fingerprint in `backend/engine/fingerprint.py`: `make_copy` and `identify`, so a leaked document points back to one employee even after copy-paste.
3. Frontend in `frontend/`: alerts sorted by score, a timeline around the selected alert, a file-drop panel for the fingerprint, and a verify evidence button.
4. Wrap-up: run the whole thing end to end, keep everything pushed to GitHub, and share the repo with the coordinators through the form.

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

On startup the tables are created and seeded with 3 employees and 5 events.
The SQLite file is `backend/leakhunt.db` and it is git-ignored.
To reseed from scratch, stop the server and delete that file.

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

The page is on http://localhost:5173 and fetches `/alerts` and `/employees` from http://localhost:8000.
Start the backend first.
Alerts stay empty until `POST /scan` has been run.

## API

| Route | What it does | Status |
| --- | --- | --- |
| `GET /employees` | All employees | Done |
| `GET /alerts` | All alerts, highest score first | Done |
| `GET /employees/{id}/timeline` | One employee's events, oldest first (404 if unknown) | Done |
| `POST /scan` | Runs `run_rules` over all events and replaces the stored alerts | Done |
| `POST /fingerprint/identify` | Upload a leaked file, get `{employee_id, confidence}` | Stub |
| `GET /evidence/verify` | Checks the event hash chain, returns `{ok, first_broken_event_id, events}` | Done |

## Data contract

The tables live in `backend/models.py`: `Employee`, `Event` and `Alert`.
Event timestamps must be timezone-aware (UTC), because SQLModel rejects naive datetimes.
Event `meta` is a JSON string holding `size`, `ip`, `device` or `domain`.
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
