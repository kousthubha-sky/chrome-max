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

Checkpoint 2 is "The Phishing Incident": develop a system to detect suspicious emails and impersonation attempts.
It builds on Checkpoint 1 with no rebuilds.
At the end we give a short presentation and a live demo covering our commit history, what Checkpoint 2 added, and both checkpoints working together end to end.
The design is in "Checkpoint 2 contract" below.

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
  models.py            Employee, Event, Email, Alert (shared contract)
  db.py                engine and session (shared)
  engine/rules.py      detection rules (Sky)
  engine/phishing.py   phishing and impersonation rules (Sky, Checkpoint 2)
  engine/chain.py      hash chain (Sky)
  engine/fingerprint.py  document fingerprint (teammate 2)
  data/seed.py         sample company data (teammate 2)
  data/emails.py       received-email seed data (teammate 2, Checkpoint 2)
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
`kind` is one of `login`, `file_open`, `download`, `email`, `usb_copy`, `email_received`.
`email` is a message the employee sent. `email_received` is one that arrived in their mailbox (Checkpoint 2).
`meta` is a JSON string.
Sizes are in bytes.

| kind | target | meta keys |
| --- | --- | --- |
| login | workstation name | `ip`, `device` |
| file_open | file path | `size`, `ip` |
| download | file path | `size`, `ip` |
| email | recipient address | `size`, `domain` |
| usb_copy | file path | `size`, `device` |
| email_received | sender address | `size`, `domain` (the sender's), `content_sha256` |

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

## Checkpoint 2 contract (phishing and impersonation)

Status: built. The `Email` model, `hash_email` and the evidence check, `engine/phishing.py`, `GET /emails/{event_id}`, the seed emails and the dashboard's email viewer all exist and match this section.
CP1 behaviour must not change: every CP1 test keeps passing and CP1 rules keep their names and scores.

### Data

`Email` has one row per `email_received` Event: `id`, `event_id` (unique), `sender_name`, `sender_address`, `reply_to` (empty if absent), `recipient_address`, `subject`, `body`, `links`, `attachments`.
`links` is a JSON string, a list of `{"text": the text shown, "href": where it really goes}`.
`attachments` is a JSON string, a list of `{"name": file name, "size": bytes}`.
For the Event, `employee_id` is the recipient, `target` is the sender address and `meta` holds `size`, `domain` (the sender's) and `content_sha256`.

`content_sha256` is `engine.chain.hash_email(email)`: a SHA-256 over canonical JSON of sender_name, sender_address, reply_to, recipient_address, subject, body, links and attachments.
It never covers `id` or `event_id`.
The seed computes it first, writes it into the Event's `meta`, and only then hashes the Event into the chain.
So editing a stored message breaks the evidence check, just like editing an event does.

### API changes

| Route | Response |
| --- | --- |
| `GET /emails/{event_id}` | the `Email` row, with `links` and `attachments` still JSON strings like `meta`. 404 if the event has no email |
| `GET /evidence/verify` | same shape as before. `ok` is true only if the chain is intact and every Email still matches the `content_sha256` in its Event. `first_broken_event_id` is the earliest event that fails either check |
| `POST /scan` | same shape as before. It now also reads emails and employees |

`run_rules(events, emails=None, employees=None)` stays backwards compatible, so CP1 callers and tests keep working.
The timeline route is unchanged and now includes `email_received` events.

### The six phishing rules

They live in `backend/engine/phishing.py`, one function each, registered in `PHISHING_RULES`.
Each takes `(events, emails, employees)`, and `run_rules` runs them after the CP1 rules.
Only `email_received` events that have an Email row are examined.
`Alert.employee_id` is the recipient, `event_id` is the `email_received` event, and the plain-English `reason` names the sender.
Rule names below are the exact strings stored in `Alert.rule`.

Constants: company domain `dundermifflin.example`.
An outside sender is one whose domain is neither the company domain nor a subdomain of it.
A lookalike domain is an outside domain whose last two labels are within edit distance 2 of the company domain, or that contains `dundermifflin` or `dunder-mifflin`.

| Rule | Fires on | Score |
| --- | --- | --- |
| `display_name_spoof` | an outside sender whose `sender_name` matches an employee's name (ignoring case, punctuation and extra spaces) | 80 |
| `lookalike_domain` | a sender on a lookalike domain | 85 |
| `reply_to_mismatch` | a `reply_to` whose domain differs from the sender's domain | 60 |
| `suspicious_link` | a link whose shown text names a different domain than its `href`, or an `href` that is a bare IP address or a lookalike domain | 70 |
| `urgent_request` | an outside sender, with urgency wording (urgent, immediately, asap, today, right away, tonight) and an ask for money, credentials or files (wire, transfer, payment, gift card, password, login, usb, send me) | 50 |
| `risky_attachment` | an outside sender with an attachment ending in `.exe`, `.scr`, `.js`, `.vbs`, `.bat`, `.lnk`, `.iso`, `.docm` or `.xlsm`, or with a double extension such as `.pdf.exe` | 75 |

Legitimate mail (colleagues, vendors with plain links and ordinary attachments) must raise no alert at all, or at most a 50.

### Seed data and the demo story

`backend/data/emails.py` defines `build_received_emails() -> list[tuple[Event, Email]]`.
It returns unhashed `email_received` Events (with `content_sha256` already in `meta`) paired with their Email (with `event_id` unset).
`seed.py` merges those Events into its one chronological list, hashes everything in order, flushes, then sets each `Email.event_id` and adds the Email rows.
Add about 20 legitimate received emails, plus these three planted incidents:

1. **The boss in a hurry (impersonation).** Thu 10 Dec 16:20 UTC, to Kevin, from "Michael Scott" at `michael.scott.dm@gmail-mail.example`. It asks for the Q4 finance files on a USB drive by tonight and to keep it quiet. Fires `display_name_spoof` and `urgent_request`.
2. **The helpdesk (credential phishing).** Tue 8 Dec, to Pam and Andy, from "IT Helpdesk" at `support@dundermifflln.example`, with a "reset your password" link that shows `dundermifflin.example` but goes to `dundermifflln-login.example`. Fires `lookalike_domain`, `suspicious_link` and `urgent_request`.
3. **The invoice (malware).** Mon 14 Dec 09:40 UTC, to Oscar, from "Hammermill Accounts" at `billing@hammermill-paper.example`, with a `reply_to` at `hammermill-pay.example` and an attachment named `Invoice_4471.pdf.exe`. Fires `reply_to_mismatch` and `risky_attachment`.

The demo story ties both checkpoints together.
Kevin looks like the leaker in Checkpoint 1: on Thu 10 Dec he downloads six finance files after hours and copies one to USB.
Incident 1 shows he was manipulated three hours earlier by someone pretending to be Michael, so the real culprit is the impersonator.
The evidence chain covers the email too, so nobody can quietly edit that message afterwards.

### Who builds what

Sky: `engine/phishing.py`, `hash_email` in `engine/chain.py`, and the `main.py` changes.
Teammate 2: `data/emails.py` and the merge in `data/seed.py`.
Teammate 3: the frontend, which labels `email_received` as "Email received", opens the email from a timeline row with its red flags highlighted, and shows the new rule names.

## Ownership

Only edit the files you own.
If you need a change in someone else's file, ask the owner.

| Owner | Files | Branch |
| --- | --- | --- |
| Sky | `backend/main.py`, `backend/engine/rules.py`, `backend/engine/chain.py`, `backend/engine/phishing.py` | `sky/engine` |
| Teammate 2 | `backend/data/seed.py`, `backend/data/emails.py`, `backend/engine/fingerprint.py` | `t2/data` |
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
