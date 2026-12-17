# LeakHunt - system review

This document explains what LeakHunt is made of, how data flows through it, where the complexity lives, and what could go wrong.
It describes the code as it is on the Checkpoint 2 build, and section 12 reviews how phishing detection was added.
Every number here was measured from the repo, not estimated.
For rehearsing the demo and the judges' questions, read `docs/STUDY_GUIDE.md` after this.

## 1. What the system does

LeakHunt is a digital forensic system for a fictional paper company (Dunder Mifflin) whose confidential sales data is leaking.
It answers four questions:

| Question | Answered by |
| --- | --- |
| Who looks suspicious, and why? | The rules engine, which turns raw activity into scored alerts |
| What else did that person do around that moment? | The employee timeline |
| Can we trust the log we are looking at? | The hash chain and `GET /evidence/verify` |
| Whose copy of this leaked document is it? | The document fingerprint |

Checkpoint 2 adds a fifth question: is this email trying to trick someone?
That is built on the same event stream (section 12).

## 2. Architecture at a glance

```mermaid
flowchart LR
  subgraph Browser
    UI["React dashboard (frontend/)"]
  end
  subgraph Backend["FastAPI backend (backend/)"]
    API["main.py - 7 routes"]
    RULES["engine/rules.py - 4 leak rules"]
    PHISH["engine/phishing.py - 6 phishing rules"]
    CHAIN["engine/chain.py - hash chain and email digests"]
    FP["engine/fingerprint.py - 2 layers"]
    SEED["data/seed.py - sample company"]
  end
  DB[("SQLite by default, Neon Postgres via DATABASE_URL")]
  UI -- "JSON over HTTP" --> API
  API --> RULES
  API --> PHISH
  API --> CHAIN
  API --> FP
  API <--> DB
  SEED -- "first start only" --> DB
```

Three ideas hold the design together:

1. **One shared contract.** `backend/models.py`, the API table in the README and the rule constants in `rules.py` fixed the tables, the API shapes and the rule scores up front, so four people could build in parallel without meeting.
2. **Everything is an event.** Logins, file opens, downloads, emails and USB copies are all rows in one `Event` table.
   Rules, the timeline and the chain all work on that single stream.
3. **Evidence is chained.** Each event stores a hash of itself and the previous event, so changing history leaves a visible break.

## 3. The workflows

### Startup

1. `uvicorn` imports `main.py`, which builds the database engine from `db.py`.
2. On startup `create_db()` creates any missing tables.
3. `seed()` inserts 12 employees, 297 events and the 24 received emails among them, but only if the employee table is empty.
4. Each seeded event is hashed into the chain in chronological order, and each email's content digest is sealed into its event first.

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

## 4. Components

| Component | Responsibility | Non-blank lines | Tests |
| --- | --- | --- | --- |
| `backend/main.py` | The 7 routes, startup, open CORS | 65 | `test_api.py` (7) |
| `backend/models.py` | The 4 tables and the event kinds | 43 | `test_models.py` (3) |
| `backend/db.py` | Choosing SQLite or Postgres, sessions | 37 | `test_db.py` (6) |
| `backend/engine/rules.py` | The 4 leak rules and `run_rules` | 161 | `test_rules.py` (12) |
| `backend/engine/phishing.py` | The 6 phishing and impersonation rules | 162 | `test_phishing.py` (11) |
| `backend/engine/chain.py` | Event hash chain, email digests, the evidence check | 97 | `test_chain.py` (14) |
| `backend/engine/fingerprint.py` | `make_copy`, `identify` | 107 | `test_fingerprint.py` (50) |
| `backend/data/seed.py` | The sample company and the planted leaks | 195 | `test_seed.py` (6) |
| `backend/data/emails.py` | 24 received emails, three planted phishing incidents | 122 | `test_emails_seed.py` (7) |
| `frontend/src` | Dashboard, API module, helpers, email viewer, styles | 1,333 | `lib.test.js` (12) |

The backend source is 989 lines and its tests are 804 lines, so there is roughly one line of test for every 1.2 lines of code.

## 5. Data model and the hash chain

**Tables.** `Employee` (id, name, role, clearance), `Event` (id, ts, employee_id, kind, target, meta, prev_hash, hash), `Alert` (id, event_id, employee_id, rule, score, reason), and `Email` (the content of each received message, Checkpoint 2).

**Event.meta** is a JSON string whose keys depend on the kind: `ip`, `device`, `size`, `domain`, and `content_sha256` for received emails.
Storing it as text keeps the schema stable while each kind carries different details.

**The chain.** Event 1 has `prev_hash` equal to 64 zeros.
Every later event's `prev_hash` is the previous event's `hash`.
`hash` is a SHA-256 over canonical JSON of ts, employee_id, kind, target, meta and prev_hash.
It never covers `id`, because the id does not exist until the insert, and it normalises `ts` to UTC so the hash survives a trip through the database.

A real example from the seed data, around Jim's leak:

| Event | prev_hash | hash | What it is |
| --- | --- | --- | --- |
| #295 | `0181e316fc..` | `f9c2525736..` | a file opened |
| #296 | `f9c2525736..` | `52ca3a869a..` | Jim downloads `clients/client_list.csv` |
| #297 | `52ca3a869a..` | `9c62fd5549..` | Jim copies it to USB |

Changing #296's target to something innocent makes `verify_chain` return `(False, 296)`, and restoring it returns `(True, None)`.
This was run against the real seed data.

**What the chain does not protect against:** someone who rewrites every hash from the edit onwards, or deletes events from the end, passes verification.
Closing that needs the latest hash stored somewhere the database administrator cannot write.
This is written down as a known limit in `chain.py`.

**Received emails (Checkpoint 2).** Each received email is also an event, so it sits in the same chain.
Its content (sender, reply-to, subject, body, links, attachments) lives in the `Email` table, and a SHA-256 of that content is stored inside the event's `meta` as `content_sha256` before the event is hashed.
`verify_emails` recomputes the digest of every stored email, and `verify_evidence` combines that with the chain check and reports the earliest failure.
So editing an email body is caught and names that email's event, and rewriting the stored digest to match is caught too, because the event's own hash then no longer fits.

## 6. The detection engine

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

On the seed data the four leak rules produce 26 alerts: 15 `after_hours_access`, 7 `external_email`, 2 `bulk_download` and 2 `usb_after_download`.
The three planted leaks score 85 (Kevin), 90 (Ryan) and 85 (Jim), the red herring Dwight stays at 35, and ordinary staff stay at 50 or below.
That gap is the point of the scoring: real leaks must stand out from normal behaviour.

### The phishing rules (Checkpoint 2)

They live in `engine/phishing.py`, take the events plus the emails and employees, and examine only received emails.
The alert goes to the recipient and its reason names the sender.

| Rule | Fires on | Score |
| --- | --- | --- |
| `display_name_spoof` | an outside sender whose display name is an employee's name | 80 |
| `lookalike_domain` | a sender domain within 2 edits of ours, or containing our brand | 85 |
| `reply_to_mismatch` | a Reply-To on a different domain than the sender's | 60 |
| `suspicious_link` | a link whose shown text names another domain, a bare IP, or a lookalike | 70 |
| `urgent_request` | an outside sender who pressures the reader and asks for money, credentials or files | 50 |
| `risky_attachment` | an outside sender's program or macro file, even behind a document name | 75 |

On the seed data they raise 10 alerts, all on the three planted incidents, and the 20 ordinary emails raise none.
A full scan therefore produces 36 alerts.

## 7. The fingerprint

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

## 8. The frontend

The dashboard is plain React with no UI library.
All backend calls live in `api.js`, and the pure logic (sorting, formatting, the timeline window) lives in `lib.js` so it can be unit tested without a browser.

The state flow is small: the app loads employees and alerts, selecting an alert sets the employee and the highlighted event, and the timeline is fetched for that employee.
The timeline's loading state is derived during render rather than set in an effect, which is what keeps lint clean.

Mock mode (`VITE_USE_MOCK=true`) answers from generated JSON.
The mock events are a real hash chain and the mock alerts are what the real rules produce for them, so the mock cannot drift from the backend contract unnoticed.

## 9. Complexity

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

With 297 events everything is instant, and nothing here would hurt at tens of thousands of events.
The first place real scale would bite is `/scan` loading all events at once, then the alert list rendering without paging.

### System complexity

| Measure | Count |
| --- | --- |
| Tables | 4 |
| Routes | 7 |
| Detection rules | 10 (4 leak rules, 6 phishing rules) |
| Backend dependencies | 8 |
| Frontend runtime dependencies | 2 (React and React DOM) |
| Moving parts a new person must learn | the event stream, the chain, the rules list, the two fingerprint layers |

Complexity is concentrated in two places: `fingerprint.py`, which has the only real statistics, and `seed.py`, which has to produce data that the rules, chain and fingerprint all agree on.
Everything else is deliberately flat.

### How hard is it to change?

| Change | Touches |
| --- | --- |
| Add a leak rule | one function and one line in `RULES` in `rules.py`, one test, optionally a label in `lib.js` |
| Add a phishing rule | one function and one line in `PHISHING_RULES` in `phishing.py`, one test, a label in `lib.js` (and a field mapping there if it should highlight part of the email) |
| Change a threshold | a constant at the top of `rules.py`, the tests |
| Add an event kind | `EVENT_KINDS` in `models.py`, the data contract in the README, a label in `lib.js` |
| Add a fingerprint word pair | append to `WORD_PAIRS` (never reorder, or old copies stop matching) |
| Change which fields are hashed | `chain.py`, then reseed, because every stored hash becomes invalid |
| Move to Neon | set `DATABASE_URL`, nothing else |

## 10. Design decisions and trade-offs

| Decision | Why | Cost |
| --- | --- | --- |
| Rules are plain functions in a list | easy to read, test and extend | no rule configuration at runtime |
| `/scan` replaces all alerts | repeatable, never piles up duplicates | alert ids change on every scan, and analyst notes could not attach to alerts |
| One event table for everything | one chain, one timeline, simple queries | `meta` is untyped JSON text |
| Stateless fingerprint | no storage, nothing to leak or lose | cannot revoke or rotate a fingerprint, and changing `WORD_PAIRS` invalidates old copies |
| Significance-based confidence | an honest number instead of a made-up one | needs enough word pairs in the sample |
| UTC everywhere, timezone-aware | no timezone bugs, stable hashes | business hours are fixed to UTC |
| SQLite by default, Neon optional | zero setup for the team | two database paths to keep working |
| Contract-first (models and API shapes agreed up front) | four people, almost no merge conflicts | the agreed shapes must be kept true |
| Mock mode in the frontend | frontend work never waits for the backend | mock data must be regenerated if the contract changes |

## 11. Risks and limits

Ranked roughly by how much they matter for a real deployment.

1. **The chain's ceiling.** A whole-chain rewrite or tail truncation is undetectable (section 5).
2. **No authentication.** Anyone who can reach the API can read everything and run a scan, and CORS is open for local development.
3. **Fingerprint limits.** Retyping a document by hand changes the words, the word pairs are English only, and a short excerpt with the zero-width marks stripped may hold too few pairs to answer.
4. **Thresholds tuned on synthetic data.** The seed makes the scores separate neatly.
   Real traffic would need tuning, and the six ordinary client emails that score 50 show the `external_email` rule is already noisy.
5. **Live Postgres is untested.** The SQLite path is fully tested.
   The Neon path has unit tests for URL handling and a checked table definition, but no run against a real Postgres, and the chain depends on ids following insert order.
6. **No browser-level testing.** The frontend has lint, a build, 12 unit tests on its helpers and a one-off server-side render of the new components, but no component or end-to-end tests, and nobody has looked at it in a browser yet.
7. **Tables are created, never migrated.** A schema change needs a manual drop and reseed.
8. **Concurrent scans.** Two scans at once would race on replacing the alerts.
   Fine for a demo, not for production.
9. **Phishing heuristics.** The phishing rules are word lists, edit distance and extension lists, so a paraphrase, a lookalike built from look-alike letters, or a payload in an ordinary file type would pass.
   They also read only what the email says, not whether it truly came from the claimed server (no SPF or DKIM checks).

## 12. Checkpoint 2: how phishing detection was added

Checkpoint 2 asked for detection of suspicious emails and impersonation attempts, extending Checkpoint 1.
It was added without changing any Checkpoint 1 behaviour: the leak rules still raise exactly 26 alerts on the seed data, and the only existing test touched was one table in the seed test that learned the new event kind.

| Module | What changed | Why it is safe |
| --- | --- | --- |
| `models.py` | `Email` table and the `email_received` event kind | the new table is created automatically, and CP1 rules ignore the new kind |
| `chain.py` | `hash_email`, `verify_emails`, `verify_evidence` | seeding and verification share one canonical form, and a test pins it |
| `phishing.py` | six rules in `PHISHING_RULES` | each takes `(events, emails, employees)` and has its own tests |
| `rules.py` | `run_rules(events, emails=None, employees=None)` | calling it with events alone behaves exactly as before |
| `main.py` | `GET /emails/{event_id}`, scan and verify read emails | `/evidence/verify` keeps its response shape |
| `emails.py`, `seed.py` | 20 ordinary emails and 3 incidents merged into the one chain | a test pins that the incidents raise exactly 10 alerts and the ordinary mail none |
| Frontend | email viewer, labels, regenerated mock data | emails render as plain text, and links are shown but never clickable |

**The story the data tells.**
On Thursday 10 December at 16:20 UTC an email arrives for Kevin that says it is from Michael Scott but comes from a free-mail address.
It asks, urgently, for the Q4 finance files on a USB drive.
At 19:30 Kevin downloads six finance files and later copies one to USB, which is why the Checkpoint 1 rules flag him.
Together the two checkpoints show Kevin was manipulated, and the impersonator is the one to find.
The email's content is sealed into the evidence chain, so nobody can quietly edit it afterwards.
The other two incidents are a lookalike-domain credential phish to Pam and Andy and an invoice to Oscar with a switched reply-to and a program disguised as a PDF.

**Limits of the heuristics** are in section 11, item 9.
Beyond those, emails are modelled as received only, and attachments are judged by name, not by content.

**Open questions.**
Should an impersonation alert also appear against the person being impersonated (Michael), not only the recipient?
Should a rule link a suspicious email to later after-hours activity by the same person automatically, instead of the analyst joining the dots?
Should sender authentication results (SPF, DKIM) be part of the data?

## 13. Reviewer checklist

Run these from the repo root.
Each should pass on a clean checkout.

```powershell
cd backend; python -m pytest
```

```powershell
cd frontend; npm run lint; npm test; npm run build
```

Then check by hand:

- [ ] `python -m pytest` reports 116 passed with no warnings.
- [ ] A fresh start seeds 12 employees and `/evidence/verify` says 297 events intact.
- [ ] Run scan creates 36 alerts, with Ryan's 90 on top, then four 85s (Kevin, Jim, and the lookalike phish to Pam and Andy).
- [ ] Editing one event in the database makes Verify evidence name that event.
- [ ] The Name spoofing alert on Kevin opens his email with the From line and the body highlighted.
- [ ] Editing that email's body in the database makes Verify evidence name event 226.
- [ ] `backend/data/samples/leaked_copy_ryan.txt` identifies as Ryan, and `leaked_copy_unmarked.txt` identifies as nobody.
- [ ] No secret is committed: `backend/.env` is ignored and only `.env.example` is tracked.
