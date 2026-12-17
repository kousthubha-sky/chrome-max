# LeakHunt - system review

This document explains what LeakHunt is made of, how data flows through it, where the complexity lives, and what could go wrong.
It describes the code as it is on `main`, except section 12, which reviews the planned Checkpoint 2 design.
Every number here was measured from the repo, not estimated.
For rehearsing the demo and the judges' questions, read `docs/STUDY_GUIDE.md` after this.

## 1.
What the system does

LeakHunt is a digital forensic system for a fictional paper company (Dunder Mifflin) whose confidential sales data is leaking.
It answers four questions:

| Question | Answered by |
| --- | --- |
| Who looks suspicious, and why? | The rules engine, which turns raw activity into scored alerts |
| What else did that person do around that moment? | The employee timeline |
| Can we trust the log we are looking at? | The hash chain and `GET /evidence/verify` |
| Whose copy of this leaked document is it? | The document fingerprint |

Checkpoint 2 adds a fifth question: is this email trying to trick someone?
That part is designed (section 12) but not built.

## 2.
Architecture at a glance

```mermaid
flowchart LR
  subgraph Browser
    UI["React dashboard (frontend/)"]
  end
  subgraph Backend["FastAPI backend (backend/)"]
    API["main.py - 6 routes"]
    RULES["engine/rules.py - 4 rules"]
    CHAIN["engine/chain.py - hash chain"]
    FP["engine/fingerprint.py - 2 layers"]
    SEED["data/seed.py - sample company"]
  end
  DB[("SQLite by default, Neon Postgres via DATABASE_URL")]
  UI -- "JSON over HTTP" --> API
  API --> RULES
  API --> CHAIN
  API --> FP
  API <--> DB
  SEED -- "first start only" --> DB
```

Three ideas hold the design together:

1. **One shared contract.** `backend/models.py` and `CLAUDE.md` define the tables, the API shapes and the rule scores, so four people could build in parallel without meeting.
2. **Everything is an event.** Logins, file opens, downloads, emails and USB copies are all rows in one `Event` table.
   Rules, the timeline and the chain all work on that single stream.
3. **Evidence is chained.** Each event stores a hash of itself and the previous event, so changing history leaves a visible break.

## 3.
The workflows

### Startup

1. `uvicorn` imports `main.py`, which builds the database engine from `db.py`.
2. On startup `create_db()` creates any missing tables.
3. `seed()` inserts 12 employees and 273 events, but only if the employee table is empty.
4. Each seeded event is hashed into the chain in chronological order.

### Scan, then investigate

```mermaid
sequenceDiagram
  actor Analyst
  participant UI as Dashboard
  participant API as FastAPI
  participant Rules as engine/rules.py
  participant DB as Database
  Analyst->>UI: click Run scan
  UI->>API: POST /scan
  API->>DB: read all events
  API->>Rules: run_rules(events)
  Rules-->>API: list of Alert objects
  API->>DB: delete old alerts, insert new ones
  API-->>UI: alerts_created
  UI->>API: GET /alerts
  API-->>UI: alerts, highest score first
  Analyst->>UI: click an alert
  UI->>API: GET /employees/{id}/timeline
  API-->>UI: that person's events, oldest first
  UI-->>Analyst: window of 5 events either side, flagged event highlighted
```

### Verify the evidence

1. The dashboard calls `GET /evidence/verify`.
2. The backend reads every event in id order and calls `verify_chain`.
3. For each event it checks two things: `prev_hash` equals the previous event's hash, and `hash` equals a fresh hash of the event's content.
4. The first failure is returned as `first_broken_event_id`, and the timeline marks that row "Tampered".

### Trace a leaked document

1. The analyst drops a file on the panel, which sends it to `POST /fingerprint/identify`.
2. The backend decodes it as text and calls `identify(text, employees)`.
3. Layer 1 looks for the invisible mark.
   If it finds a known code, that is the answer.
4. Otherwise layer 2 compares the word choices against every employee's expected choices and answers only if the match is statistically convincing.

## 4.
Components

| Component | Responsibility | Non-blank lines | Tests |
| --- | --- | --- | --- |
| `backend/main.py` | The 6 routes, startup, open CORS | 55 | `test_api.py` (4) |
| `backend/models.py` | The 4 tables and the event kinds | 43 | `test_models.py` (3) |
| `backend/db.py` | Choosing SQLite or Postgres, sessions | 37 | `test_db.py` (6) |
| `backend/engine/rules.py` | The 4 detection rules and `run_rules` | 153 | `test_rules.py` (12) |
| `backend/engine/chain.py` | `hash_event`, `verify_chain` | 46 | `test_chain.py` (7) |
| `backend/engine/fingerprint.py` | `make_copy`, `identify` | 107 | `test_fingerprint.py` (50) |
| `backend/data/seed.py` | The sample company and the planted leaks | 187 | `test_seed.py` (6) |
| `frontend/src` | Dashboard, API module, helpers, styles | 1,041 | `lib.test.js` (8) |

The backend source is 628 lines and its tests are 471 lines, so there is roughly one line of test for every 1.3 lines of code.

## 5.
Data model and the hash chain

**Tables.** `Employee` (id, name, role, clearance), `Event` (id, ts, employee_id, kind, target, meta, prev_hash, hash), `Alert` (id, event_id, employee_id, rule, score, reason), and for Checkpoint 2 `Email`.

**Event.meta** is a JSON string whose keys depend on the kind: `ip`, `device`, `size`, `domain`.
Storing it as text keeps the schema stable while each kind carries different details.

**The chain.** Event 1 has `prev_hash` equal to 64 zeros.
Every later event's `prev_hash` is the previous event's `hash`.
`hash` is a SHA-256 over canonical JSON of ts, employee_id, kind, target, meta and prev_hash.
It never covers `id`, because the id does not exist until the insert, and it normalises `ts` to UTC so the hash survives a trip through the database.

A real example from the seed data, around Jim's leak:

| Event | prev_hash | hash | What it is |
| --- | --- | --- | --- |
| #271 | `ee58171d97..` | `54e1c2e3a9..` | a file opened |
| #272 | `54e1c2e3a9..` | `ae08d3b9ad..` | Jim downloads `clients/client_list.csv` |
| #273 | `ae08d3b9ad..` | `8f9158108d..` | Jim copies it to USB |

Changing #272's target to something innocent makes `verify_chain` return `(False, 272)`, and restoring it returns `(True, None)`.
This was run against the real seed data.

**What the chain does not protect against:** someone who rewrites every hash from the edit onwards, or deletes events from the end, passes verification.
Closing that needs the latest hash stored somewhere the database administrator cannot write.
This is written down as a known limit in `chain.py`.

## 6.
The detection engine

Each rule is one plain function from a list of events to a list of alerts.
`RULES` is just a list of those functions, and `run_rules` sorts the events by time and runs them all.
Adding a rule means writing one function and appending it to the list.

| Rule | Fires on | Score |
| --- | --- | --- |
| `after_hours_access` | login or file open outside 07:00-19:00 UTC Mon-Fri | 35 |
| | download or USB copy outside those hours | 55 |
| `bulk_download` | one download of 1 MB or more | 65 |
| | one download of 10 MB or more | 80 |
| | the 5th download by one person inside 30 minutes | 75 |
| `usb_after_download` | USB copy within 30 min of downloading the same file | 85 |
| | the same after merely opening the file | 70 |
| `external_email` | email to a domain outside the company | 50 |
| | the same, 100 KB or more | 70 |
| | the same, 1 MB or more | 90 |

On the seed data a scan produces 26 alerts: 15 `after_hours_access`, 7 `external_email`, 2 `bulk_download` and 2 `usb_after_download`.
The three planted leaks score 85 (Kevin), 90 (Ryan) and 85 (Jim), the red herring Dwight stays at 35, and ordinary staff stay at 50 or below.
That gap is the point of the scoring: real leaks must stand out from normal behaviour.

## 7.
The fingerprint

The fingerprint needs no database table.
Everything is derived from the employee id with a hash, so `identify` can recompute every employee's fingerprint from the employee list alone.

**Layer 1, the invisible mark.** A 24-bit code is written as zero-width characters after every sentence.
The sample memo gets 16 marks, which is 384 invisible characters, and the visible text is word-for-word the same length (235 words).
It survives CRLF line endings, trimmed spaces, Unicode normalisation and partial copies.

**Layer 2, word choices.** There are 26 interchangeable word pairs (big/large, begin/start, use/employ and so on), and each employee has a fixed pick per pair.
Real output for one sentence of the memo:

| Copy | Text |
| --- | --- |
| Ryan | We closed a **large** contract with the county school district, and Scranton **also** beat its target |
| Kevin | We closed a **large** contract with the county school district, and Scranton **likewise** beat its target |
| Jim | We closed a **big** contract with the county school district, and Scranton **likewise** beat its target |

This survives apps that strip zero-width characters, because it is ordinary text.

**Confidence for layer 2** is 1 minus the chance that a document with no fingerprint would match some employee this well by luck.
With 12 employees and a perfect match, 11 distinct word pairs give a 0.6% chance of fooling us, so the answer is accepted at 99.4%.
With 10 pairs the chance is 1.2%, which is over the 1% limit, so it refuses to answer.
Random text with all 26 slots fooled it 8 times in 3,000 (0.27%).

## 8.
The frontend

The dashboard is plain React with no UI library.
All backend calls live in `api.js`, and the pure logic (sorting, formatting, the timeline window) lives in `lib.js` so it can be unit tested without a browser.

The state flow is small: the app loads employees and alerts, selecting an alert sets the employee and the highlighted event, and the timeline is fetched for that employee.
The timeline's loading state is derived during render rather than set in an effect, which is what keeps lint clean.

Mock mode (`VITE_USE_MOCK=true`) answers from generated JSON.
The mock events are a real hash chain and the mock alerts are what the real rules produce for them, so the mock cannot drift from the backend contract unnoticed.

## 9.
Complexity

### Algorithmic

| Operation | Time | Notes |
| --- | --- | --- |
| `hash_event` | O(size of one event) | constant for practical purposes |
| `verify_chain` | O(n) | one pass, constant extra memory |
| `run_rules` | O(n log n) | one sort, then four O(n) passes. The bulk-download window uses a deque, so each event enters and leaves once |
| `POST /scan` | O(n) | reads every event, rewrites every alert |
| Timeline | O(k) | k is one person's events, indexed by employee |
| `make_copy` | O(L) | L is the text length, a few regex passes |
| `identify` | O(L + E x P) | E employees, P = 26 word pairs. Tiny |
| Seed | about 10 weekdays x 12 people | runs once |

With 273 events everything is instant, and nothing here would hurt at tens of thousands of events.
The first place real scale would bite is `/scan` loading all events at once, then the alert list rendering without paging.

### System complexity

| Measure | Count |
| --- | --- |
| Tables | 3 (4 with Checkpoint 2) |
| Routes | 6 |
| Detection rules | 4 (10 with Checkpoint 2) |
| Backend dependencies | 8 |
| Frontend runtime dependencies | 2 (React and React DOM) |
| Moving parts a new person must learn | the event stream, the chain, the rules list, the two fingerprint layers |

Complexity is concentrated in two places: `fingerprint.py`, which has the only real statistics, and `seed.py`, which has to produce data that the rules, chain and fingerprint all agree on.
Everything else is deliberately flat.

### How hard is it to change?

| Change | Touches |
| --- | --- |
| Add a detection rule | one function and one line in `RULES` in `rules.py`, one test, optionally a label in `lib.js` |
| Change a threshold | a constant at the top of `rules.py`, the table in `CLAUDE.md`, the tests |
| Add an event kind | `EVENT_KINDS` in `models.py`, the contract table, a label in `lib.js` |
| Add a fingerprint word pair | append to `WORD_PAIRS` (never reorder, or old copies stop matching) |
| Change which fields are hashed | `chain.py`, then reseed, because every stored hash becomes invalid |
| Move to Neon | set `DATABASE_URL`, nothing else |

## 10.
Design decisions and trade-offs

| Decision | Why | Cost |
| --- | --- | --- |
| Rules are plain functions in a list | easy to read, test and extend | no rule configuration at runtime |
| `/scan` replaces all alerts | repeatable, never piles up duplicates | alert ids change on every scan, and analyst notes could not attach to alerts |
| One event table for everything | one chain, one timeline, simple queries | `meta` is untyped JSON text |
| Stateless fingerprint | no storage, nothing to leak or lose | cannot revoke or rotate a fingerprint, and changing `WORD_PAIRS` invalidates old copies |
| Significance-based confidence | an honest number instead of a made-up one | needs enough word pairs in the sample |
| UTC everywhere, timezone-aware | no timezone bugs, stable hashes | business hours are fixed to UTC |
| SQLite by default, Neon optional | zero setup for the team | two database paths to keep working |
| Contract-first (`CLAUDE.md`) | four people, almost no merge conflicts | the document must be kept true |
| Mock mode in the frontend | frontend work never waits for the backend | mock data must be regenerated if the contract changes |

## 11.
Risks and limits

Ranked roughly by how much they matter for a real deployment.

1. **The chain's ceiling.** A whole-chain rewrite or tail truncation is undetectable (section 5).
2. **No authentication.** Anyone who can reach the API can read everything and run a scan, and CORS is open for local development.
3. **Fingerprint limits.** Retyping a document by hand changes the words, the word pairs are English only, and a short excerpt with the zero-width marks stripped may hold too few pairs to answer.
4. **Thresholds tuned on synthetic data.** The seed makes the scores separate neatly.
   Real traffic would need tuning, and the six ordinary client emails that score 50 show the `external_email` rule is already noisy.
5. **Live Postgres is untested.** The SQLite path is fully tested.
   The Neon path has unit tests for URL handling and a checked table definition, but no run against a real Postgres, and the chain depends on ids following insert order.
6. **No browser-level testing.** The frontend has lint, a build and 8 unit tests on its helpers, but no component or end-to-end tests, and nobody has looked at it in a browser yet.
7. **Tables are created, never migrated.** A schema change needs a manual drop and reseed.
8. **Concurrent scans.** Two scans at once would race on replacing the alerts.
   Fine for a demo, not for production.

## 12.
Checkpoint 2 design review (not built yet)

Checkpoint 2 asks for detection of suspicious emails and impersonation attempts, extending Checkpoint 1.
The full contract is in `CLAUDE.md`, and the `Email` model and the `email_received` event kind already exist on branch `sky/cp2-contract`.

**The approach.** Received emails become events in the same chain, each with an `Email` row holding sender, reply-to, subject, body, links and attachments.
Six new rules read those rows: `display_name_spoof`, `lookalike_domain`, `reply_to_mismatch`, `suspicious_link`, `urgent_request` and `risky_attachment`.
They produce ordinary alerts, so the same scan, the same alert list and the same timeline work unchanged.

**Why this is safe.** The existing rules ignore the new event kind, so Checkpoint 1 behaviour cannot change, and `run_rules` gains optional arguments so old callers keep working.

**The part worth presenting.** Each email's content gets a SHA-256 stored inside its event, so editing a message after the fact breaks the evidence check just like editing an event does.
The planted story ties both checkpoints together: Kevin looks like the leaker, but an email three hours earlier from someone pretending to be Michael shows he was manipulated.

| Module | Change | Risk |
| --- | --- | --- |
| `models.py` | done: `Email` table, `email_received` kind | low, the new table is created automatically |
| `chain.py` | add `hash_email`, extend the evidence check | medium: the canonical form must be identical at seed time and verify time |
| `phishing.py` | new, six rules | medium: word lists and edit distance will need tuning to avoid false alarms |
| `rules.py`, `main.py` | optional arguments, `/emails/{id}`, scan loads emails | low |
| `seed.py`, `emails.py` | merge about 25 emails into the single chain | medium: touches a teammate's file, and ordering must stay chronological |
| Frontend | label, open-email view with red flags, rule names | low |

**Open questions.**
Should an impersonation alert attach to the person who received the email (the current design) or to the person being impersonated?
Should sent replies be modelled, or only received mail?
Do we want a rule that links the two checkpoints automatically, for example "after-hours downloads within hours of a suspicious email", or is the story enough?

## 13.
Reviewer checklist

Run these from the repo root.
Each should pass on a clean checkout.

```powershell
cd backend; python -m pytest
```

```powershell
cd frontend; npm run lint; npm test; npm run build
```

Then check by hand:

- [ ] `python -m pytest` reports 88 passed with no warnings.
- [ ] A fresh start seeds 12 employees and `/evidence/verify` says 273 events intact.
- [ ] Run scan creates 26 alerts and the three planted leaks are the top scores.
- [ ] Editing one event in the database makes Verify evidence name that event.
- [ ] `backend/data/samples/leaked_copy_ryan.txt` identifies as Ryan, and `leaked_copy_unmarked.txt` identifies as nobody.
- [ ] No secret is committed: `backend/.env` is ignored and only `.env.example` is tracked.
