# LeakHunt - project context

Read this file first, before you touch anything.
It is the shared contract for the whole team.
If the code and this file disagree, tell Sky before changing either.

## The goal

We are building LeakHunt for BRANCH WARS: CODE EDITION (EXCEPTIONS 2026, The Office Edition).
Our path is Path 1, Corporate Espionage: "Who leaked the data?".
Someone is stealing Dunder Mifflin's confidential paper sales data.

Checkpoint 1 asks for a digital forensic investigation system that can identify and investigate potential data leaks.
Identify means spot the potential leaks.
In our system that is the rules engine and its alerts.
Investigate means dig into each leak and follow the evidence.
In our system that is the employee timeline, the tamper-evident event chain and the document fingerprint.
Commit it means a working first version, pushed to GitHub.

Four checkpoints exist in total, and the later ones are revealed later.
Each one builds on the last, so keep everything extensible and never start afresh.

Checkpoint 1 is done when all of these hold:

1. The system does what the path memo asks for.
2. It runs end to end as a first version.
3. The work is committed in Git and pushed to GitHub.
4. The repo is shared with the coordinators through the form.
5. It is built to grow, because at Checkpoint 2 we walk the judges through it.
6. No work is done outside the allotted schedule.

## Stack and layout

Python FastAPI + SQLModel backend, React (Vite, plain JavaScript) frontend.
The database is SQLite by default, or Neon Postgres when `DATABASE_URL` is set in `backend/.env` (see README.md).

```
backend/
  main.py              routes (Sky)
  models.py            Employee, Event, Alert (shared contract)
  db.py                engine and session (shared)
  engine/rules.py      detection rules (Sky)
  engine/chain.py      hash chain (Sky)
  engine/fingerprint.py  document fingerprint (teammate 2)
  data/seed.py         sample company data (teammate 2)
frontend/              React app (teammate 3)
```

Run steps are in README.md.
Backend: `cd backend`, activate `.venv`, `uvicorn main:app --reload`, on http://localhost:8000.
Frontend: `cd frontend`, `npm install`, `npm run dev`, on http://localhost:5173.

## Data contract (backend/models.py)

Employee: `id` (str slug such as "dwight"), `name`, `role`, `clearance` (int 1 to 3).

Event: `id` (int, assigned on insert), `ts`, `employee_id`, `kind`, `target`, `meta`, `prev_hash`, `hash`.
`ts` must be timezone-aware UTC.
SQLModel rejects naive datetimes.
The API returns it as ISO 8601, for example `2026-12-14T17:45:00Z`.
`kind` is one of `login`, `file_open`, `download`, `email`, `usb_copy`.
`meta` is a JSON string.
Sizes are in bytes.

| kind | target | meta keys |
| --- | --- | --- |
| login | workstation name | `ip`, `device` |
| file_open | file path | `size`, `ip` |
| download | file path | `size`, `ip` |
| email | recipient address | `size`, `domain` |
| usb_copy | file path | `size`, `device` |

Alert: `id`, `event_id`, `employee_id`, `rule`, `score` (int 0 to 100), `reason` (plain English).

### The hash chain

Events form one chain in chronological order, which is also id order.
The first event has `prev_hash` equal to `GENESIS_HASH` (64 zeros, defined in `engine/chain.py`).
Every later event has `prev_hash` equal to the previous event's `hash`.
`hash` is `engine.chain.hash_event(event, prev_hash)`, a SHA-256 over ts, employee_id, kind, target, meta and prev_hash.
It never covers `id`, because the id only exists after the insert.
So seed code builds each event, sets `prev_hash`, sets `hash`, and only then adds it, in chronological order.

## API contract

Base URL http://localhost:8000.
CORS is open for local dev.

| Route | Response |
| --- | --- |
| `GET /employees` | `[Employee]` |
| `GET /alerts` | `[Alert]`, highest score first |
| `GET /employees/{id}/timeline` | `[Event]`, oldest first. 404 if the employee is unknown |
| `POST /scan` | `{"alerts_created": int}`. Runs every rule and replaces all stored alerts |
| `POST /fingerprint/identify` | multipart form with one file field named `file`. Returns `{"employee_id": str or null, "confidence": float 0.0 to 1.0}` |
| `GET /evidence/verify` | `{"ok": bool, "first_broken_event_id": int or null, "events": int}` |

Run the backend tests from `backend` with `python -m pytest`.

## The four detection rules

All rules live in `backend/engine/rules.py`, one function each, registered in a list.
Each rule returns Alerts, one per offending event, with a plain-English `reason`.
Rule names below are the exact strings stored in `Alert.rule`.

Constants: company domain `dundermifflin.example`.
Business hours are 07:00 up to 19:00 UTC, Monday to Friday.
A big file is 1,000,000 bytes or more.
A huge file is 10,000,000 bytes or more.

| Rule | Fires on | Score |
| --- | --- | --- |
| `after_hours_access` | a `login` or `file_open` outside business hours | 35 |
| | a `download` or `usb_copy` outside business hours | 55 |
| `bulk_download` | one `download` that is a big file | 65 |
| | one `download` that is a huge file | 80 |
| | the 5th `download` by one employee inside any 30 minute window | 75 |
| `usb_after_download` | a `usb_copy` within 30 minutes after a `download` of the same target by the same employee | 85 |
| | the same, but after a `file_open` of the same target | 70 |
| `external_email` | an `email` whose `meta.domain` is not the company domain | 50 |
| | the same, with a size of 100,000 bytes or more | 70 |
| | the same, with a size of 1,000,000 bytes or more | 90 |

Normal staff activity should score 50 or lower, so that planted leaks (70 and up) stand out.

## Ownership

Only edit the files you own.
If you need a change in someone else's file, ask the owner.

| Owner | Files | Branch |
| --- | --- | --- |
| Sky | `backend/main.py`, `backend/engine/rules.py`, `backend/engine/chain.py` | `sky/engine` |
| Teammate 2 | `backend/data/seed.py`, `backend/engine/fingerprint.py` | `t2/data` |
| Teammate 3 | everything under `frontend/` | `t3/frontend` |
| Teammate 4 | no files assigned yet, takes a slice of the open work | `t4/<topic>` |

Shared files are `backend/models.py`, `backend/db.py`, `backend/requirements.txt`, `.gitignore`, `README.md` and this file.
Change them only after agreeing with all four of us.

## Git habits

Never commit directly to `main` and never force-push.
Start from a fresh main: `git switch main`, `git pull`, `git switch -c <your-branch>`.
Commit small and often, with a clear imperative message, for example "Add bulk download rule".
Push after every commit or two: `git push -u origin <your-branch>`.
Stay current with `git pull --rebase origin main`.
Never commit `.venv`, `node_modules`, `dist` or `*.db`.
When your part works, open a pull request into main and tell Sky.
