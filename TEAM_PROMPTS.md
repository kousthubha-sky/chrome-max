# Team prompts

Two ready-to-paste prompts for Claude Code, one per teammate.

How to use:

1. Run `git switch main` and `git pull` so you have `CLAUDE.md` and this file.
2. Open Claude Code in the repo root.
3. Paste your prompt (the block under your heading) as your first message.

Sky's work (rules, hash chain, route wiring) lives on branch `sky/engine`.
It is not in `main` yet, so until it is merged the real chain, the real rules and the final `/evidence/verify` shape are missing from `main`.
Each prompt explains how to test against `sky/engine` without polluting your own branch.

## Teammate 2 - seed data and fingerprint (branch t2/data)

```text
You are teammate 2 on LeakHunt, a hackathon forensic system that finds and investigates data leaks at the fictional paper company Dunder Mifflin.

FIRST: read CLAUDE.md in the repo root.
It is the contract for models, routes and the four detection rules.
Do not change it.

YOUR FILES - stay inside them:
- backend/data/seed.py
- backend/engine/fingerprint.py
You may also create new files that only you use: backend/data/samples/*.txt, backend/tests/test_seed.py, backend/tests/test_fingerprint.py.
Do NOT edit any other file, including models.py, main.py, rules.py, chain.py, requirements.txt and README.md.
If you need a change anywhere else, stop and ask Sky.

SETUP (PowerShell):
git switch main
git pull
git switch -c t2/data
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install pytest

EXACT SIGNATURES - do not change them:
seed.py:         def seed(session: Session) -> None
fingerprint.py:  def make_copy(text: str, employee_id: str) -> str
fingerprint.py:  def identify(leaked_text: str, employees: list[Employee]) -> tuple[str | None, float]
Models are Employee, Event and Alert in backend/models.py.
Event.kind is one of login, file_open, download, email, usb_copy (EVENT_KINDS).
Event.meta is a JSON string.
Event.ts must be timezone-aware UTC.

PART 1 - seed.py

Requirements:
- Idempotent: if any Employee row already exists, return without doing anything. main.py calls seed() on every startup.
- Deterministic: use random.Random(42).
  No wall clock, no uuid, no network.
- Employees: 12 Office-themed people.
  Keep dwight (clearance 2), jim (1) and angela (3) exactly as they are now.
  Suggested rest: michael (Regional Manager, 3), pam (Office Administrator, 1), ryan (Temp, 1), andy (Sales Representative, 1), kevin (Accountant, 2), oscar (Accountant, 2), stanley (Sales Representative, 1), phyllis (Sales Representative, 1), toby (HR Representative, 3).
  Ids are lowercase first names.
- Events: two weeks, 2026-12-01 to 2026-12-14 inclusive, all UTC, roughly 200 to 300 events.
- Normal behaviour, on weekdays between 08:30 and 17:30 UTC: a login each morning, file_open of files that fit the role (sales/*.xlsx for sales, finance/* for accounting), small downloads (under 500 KB, at most 3 per person per day), internal emails to name@dundermifflin.example (under 100 KB).
  A rare external email under 100 KB to a client domain is fine.
  Normal activity must never score above 50 under the four rules in CLAUDE.md.
- Red herring: dwight logs in and opens files after hours a few times (rule after_hours_access, score 35) but never exfiltrates anything.
  He suspects everyone, so he must stay under 40.
- THREE planted leaks.
  Each must trigger at least two different rules and reach a score of 70 or more:
  A) The USB leak, jim: on a weekday he downloads sales/client_list.csv (about 2.4 MB) and copies the same target to USB within 10 minutes.
     Triggers bulk_download and usb_after_download.
  B) The late-night email, ryan (the temp): on a Saturday he logs in around 23:00 UTC, opens finance/q4_margins.xlsx, then emails about 1.8 MB to an address at the rival domain competitor-paper.example.
     Triggers after_hours_access and external_email.
  C) The burst, kevin: on a weekday evening around 19:30 UTC he downloads 6 or more finance files (200 to 900 KB each) within 25 minutes, then does usb_copy of one of them within 15 minutes.
     Triggers after_hours_access, bulk_download and usb_after_download.
- Hash chain (see "The hash chain" in CLAUDE.md): build all events first, sort by ts, then in that order set prev_hash (GENESIS_HASH from engine.chain for the first, otherwise the previous event's hash), set hash = hash_event(event, prev_hash), and add the event.
  Add employees first, commit once at the end.
  Never set Event.id yourself.
  Import hash_event and GENESIS_HASH from engine.chain.
- Meta keys per kind are in the table in CLAUDE.md.
  Sizes are integer bytes.

PART 2 - fingerprint.py

Requirements:
- Stateless and standard library only (hashlib, unicodedata, re are fine).
  No database, no files.
  Everything about an employee's fingerprint must be derivable from employee_id, so identify() can recompute it for every employee in the list it is given.
- make_copy(text, employee_id) returns a copy that reads the same to a human but is traceable to that employee.
- identify(leaked_text, employees) returns (employee_id, confidence) with confidence from 0.0 to 1.0, or (None, 0.0) when no fingerprint is found.
  It must never raise on odd input (empty string, binary-looking text).
- It must SURVIVE COPY-PASTE.
  Assume the leaker copies from the screen and pastes into a plain .txt: styling is lost, line endings may become CRLF, trailing spaces may be trimmed, text may be Unicode-normalized (NFKC), and some apps strip zero-width characters.
  Use two layers:
  Layer 1: an invisible code derived from employee_id, written as zero-width characters and repeated in several places so a partial copy still carries it.
  Layer 2 (the one that survives zero-width stripping): natural word or punctuation choices at fixed slots, such as interchangeable pairs (big/large, begin/start, use/employ, also/likewise) or the Oxford comma, where each employee's choices come from a hash of their id.
  identify() tries layer 1 first, then falls back to layer 2: for each employee compare the expected choices with the slots it finds, pick the best match, and require a minimum number of slots and a clear margin over the runner-up before it answers.
- Write a realistic confidential memo of about 300 words with many natural slot opportunities at backend/data/samples/q4_sales_memo.txt.
- Also commit two demo files in backend/data/samples/: leaked_copy_ryan.txt (the memo run through make_copy for ryan, then a simulated paste) and leaked_copy_unmarked.txt (the plain memo, which must identify as nobody).

STEPS (commit after each, push after every commit or two):
1. Branch and setup as above.
   Read CLAUDE.md and the three current files.
   Commit nothing yet.
2. seed.py: 12 employees.
   Commit "Seed 12 Office employees".
3. seed.py: normal two-week event generator, chained.
   Commit "Seed two weeks of normal activity".
4. seed.py: red herring plus the three planted leaks.
   Commit "Plant three leaks in the seed data".
5. backend/tests/test_seed.py with the seed acceptance checks below.
   Commit "Test seed data".
6. fingerprint.py layer 1 and the memo.
   Commit "Add invisible fingerprint layer".
7. fingerprint.py layer 2 and identify().
   Commit "Add wording fingerprint and identify".
8. backend/tests/test_fingerprint.py, the two demo files.
   Commit "Test fingerprint and add demo leaks".
9. Open a pull request into main, tell Sky which checks passed.

ACCEPTANCE CHECKS (put them in your test files, using an in-memory SQLite engine: create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool), SQLModel.metadata.create_all, then seed(session)).
Run them from the backend folder with: python -m pytest tests
Seed:
- exactly 12 employees, unique ids, clearance 1 to 3.
- every event has a known employee, kind in EVENT_KINDS, timezone-aware ts inside the two weeks, meta that parses as JSON with the keys CLAUDE.md lists for its kind.
- ids ascend with ts, and calling seed() twice still leaves 12 employees.
- chain: verify_chain(events) returns (True, None) where events are ordered by id.
- rules: run_rules(events) puts jim, ryan and kevin as the three employees with the highest top score, each at 70 or more from at least two different rules.
  dwight's top score is under 40.
  Everyone else's top score is 50 or less.
The last two checks need Sky's real engine.
See "Testing against sky/engine" below.
Fingerprint:
- for each of the 12 employees, identify(make_copy(memo, id), employees) returns (id, 0.9 or more).
- the copies for two different employees are different strings.
- after a simulated paste (CRLF line endings, trailing spaces trimmed, unicodedata.normalize NFKC) the answer is still right with confidence 0.9 or more.
- after removing every zero-width character (U+200B to U+200D, U+2060, U+FEFF) the answer is still right with confidence 0.6 or more.
- keeping only the last 50 percent of the copy, with and without zero-width characters, still identifies the right employee with confidence 0.5 or more.
- the unmarked memo and an unrelated paragraph return exactly (None, 0.0).
- end to end, once the server is running: curl.exe -F "file=@backend/data/samples/leaked_copy_ryan.txt" http://localhost:8000/fingerprint/identify returns employee_id ryan.

TESTING AGAINST sky/engine (the real chain and rules are not in main yet):
Commit your work on t2/data first.
Then:
git fetch origin
git switch -c t2/try-engine
git merge origin/sky/engine
Run the chain and rules checks there.
When done: git switch t2/data, then git branch -D t2/try-engine.
Never push t2/try-engine and never merge sky/engine into t2/data.
Once Sky merges sky/engine into main, run git pull --rebase origin main on your branch instead.

GIT HABITS: only commit to t2/data.
Small commits with clear imperative messages.
Push with git push -u origin t2/data.
Never force-push.
Never commit .venv, __pycache__ or *.db.
Do not start dev servers unless a check above needs one, and stop any you started.

FINISH by reporting: which acceptance checks pass, which could not run yet and why, and the final top alert per employee from run_rules.
```

## Teammate 3 - frontend (branch t3/frontend)

```text
You are teammate 3 on LeakHunt, a hackathon forensic system that finds and investigates data leaks at the fictional paper company Dunder Mifflin.

FIRST: read CLAUDE.md in the repo root.
It is the contract for models, routes and response shapes.
Do not change it.

YOUR FILES - stay inside them: everything under frontend/ and nothing else.
Do NOT edit anything in backend/ or any root file.
If the API does not behave as CLAUDE.md says, tell Sky instead of working around it in the backend.
Stack: Vite + React, plain JavaScript (no TypeScript), Node 20 or newer, lint with npm run lint (oxlint), build with npm run build.
Do not add a UI kit, router or state library.
A plain CSS file is fine.
Keep the page readable and clean, a forensic-dashboard feel, nothing flashy.

SETUP (PowerShell):
git switch main
git pull
git switch -c t3/frontend
cd frontend
npm install
npm run dev
The page opens on http://localhost:5173 and the API is http://localhost:8000 (CORS is open).
Today frontend/src/App.jsx is a plain page that lists alerts and employees.

THE API (exact shapes, from CLAUDE.md):
GET  /employees                  -> [{id, name, role, clearance}]
GET  /alerts                     -> [{id, event_id, employee_id, rule, score, reason}], highest score first
GET  /employees/{id}/timeline    -> [{id, ts, employee_id, kind, target, meta, prev_hash, hash}], oldest first. meta is a JSON STRING like "{\"size\": 2400000, \"device\": \"USB-SanDisk-32GB\"}". 404 for an unknown employee.
POST /scan                       -> {alerts_created: int}
POST /fingerprint/identify       -> multipart form, ONE file field named exactly "file".
Returns {employee_id: string or null, confidence: number 0 to 1}
GET  /evidence/verify            -> {ok: bool, first_broken_event_id: int or null, events: int}
kind is one of login, file_open, download, email, usb_copy. ts looks like 2026-12-14T17:45:00Z.
Rule names: after_hours_access, bulk_download, usb_after_download, external_email.
Until Sky merges sky/engine into main, POST /scan creates no alerts and /evidence/verify still returns the old stub {valid: true, events: n}.
That is why you build against mock data first.

MOCK DATA FIRST: create frontend/src/mock/ with employees.json (at least 6 people, include jim, ryan, kevin), alerts.json (at least 8 alerts, unsorted, covering all four rules and scores from 35 to 90), and timelines for at least jim and ryan (each 10 or more events, including the events the alerts point to).
Field names and types must match the models exactly: ts ISO with Z, meta a JSON string, hashes 64 hex characters.

ONE API MODULE: frontend/src/api.js is the only file that calls fetch or reads mock data.
It exports getEmployees, getAlerts, getTimeline(employeeId), runScan, identifyFile(file), verifyEvidence.
If import.meta.env.VITE_USE_MOCK === 'true' it answers from the mock files with a short fake delay, otherwise it calls http://localhost:8000.
In mock mode: runScan returns {alerts_created: 8}, identifyFile returns {employee_id: 'ryan', confidence: 0.97} unless the file name contains "unmarked" (then {employee_id: null, confidence: 0}), and verifyEvidence returns ok true, or a broken result with first_broken_event_id set to one real mock event id when the URL has ?tampered=1.
Turn mock mode on with a file frontend/.env.development.local containing VITE_USE_MOCK=true (do not commit that file; it is git-ignored through the Vite .gitignore - check it is).

FEATURES:
1. Header with the title, a "Run scan" button (POST /scan, then reload alerts, then show "N alerts created") and a "Verify evidence" button (see 5).
2. Alerts list: load /alerts and /employees.
   Sort by score descending in the browser too (ties by id), do not trust the API order.
   Each row shows a score badge (tiers: 80 and up high, 50 to 79 medium, under 50 low), the rule name, the employee's NAME (fall back to the id) and the reason.
   Rows are real buttons, selectable by mouse and keyboard, and the selected one is clearly marked.
   Empty state: "No alerts yet.
   Click Run scan."
3. Timeline around the selected alert: load /employees/{employee_id}/timeline.
   Show the employee's name, role and clearance, then the events from 5 before to 5 after the event whose id equals alert.event_id, with that event highlighted.
   Each row shows time (readable UTC), kind, target and the parsed meta (size in KB or MB, device, ip, domain).
   Parse meta in try/catch and show the raw string if it is not JSON.
   Offer a "Show full timeline" toggle.
   Add an employee dropdown so any employee's timeline can be opened even with no alert selected.
4. File-drop panel: a drop zone that takes a dragged file or a click-to-browse file, sends it as FormData field "file" to POST /fingerprint/identify, and shows the file name and size, a loading state, then either "Likely leaked by NAME (ROLE)" with a confidence percentage and a bar, or "No fingerprint found in this file" when employee_id is null.
   Reject files over 5 MB in the browser.
   Show request errors inline.
5. Verify evidence: the button calls GET /evidence/verify and shows either a green "Evidence chain intact - N events verified" or a red "Chain broken at event #ID".
   When the broken id appears in the timeline being shown, mark that row as tampered.
6. Everywhere: loading states, an error banner when the API cannot be reached ("Cannot reach the API at http://localhost:8000 - is the backend running?"), no blank page on failure, no console errors or warnings, and a layout that works at 1024 px wide and up.

STEPS (commit after each, push after every commit or two):
1. Branch and setup as above.
   Read CLAUDE.md and frontend/src/App.jsx.
   Commit nothing yet.
2. Mock data and api.js, switch to mock mode, keep the page working.
   Commit "Add API module and mock data".
3. Alerts list sorted by score with the Run scan button.
   Commit "Add sorted alerts list".
4. Timeline around the selected alert plus the employee dropdown.
   Commit "Add alert timeline".
5. File-drop panel.
   Commit "Add fingerprint drop panel".
6. Verify evidence button and the tampered marking.
   Commit "Add evidence verification".
7. Error, loading and empty states, polish, a short frontend/README.md on mock mode.
   Commit "Polish states and document mock mode".
8. Open a pull request into main and tell Sky which checks passed.

ACCEPTANCE CHECKS - run all and report the result of each:
- npm run lint has zero errors and npm run build succeeds.
- With VITE_USE_MOCK=true and the backend NOT running: alerts show sorted by score highest first; selecting an alert shows its timeline with the right event highlighted; the drop panel shows both a match (any file) and a no-fingerprint result (a file named with "unmarked"); Verify evidence shows intact, and with ?tampered=1 shows broken and marks the row.
- Against the real backend on main (mock off, backend running with the seeded 3 employees): employees load, the alerts empty state shows, and the employee dropdown opens a real timeline.
  Stopping the backend shows the error banner, not a blank page.
- Against the real engine: see below.
  Run scan creates alerts, they sort correctly, the highlighted event matches, the drop panel works against the real endpoint, and Verify evidence shows intact.
- No console errors or warnings in any of the above.

TESTING AGAINST sky/engine (the real rules and chain are not in main yet):
Commit your work on t3/frontend first.
Then:
git fetch origin
git switch -c t3/try-engine
git merge origin/sky/engine
cd backend, activate the venv, pip install -r requirements.txt, start uvicorn main:app --reload (delete backend/leakhunt.db first if it is stale), then test in the browser with mock mode off.
When done: stop the servers you started, git switch t3/frontend, git branch -D t3/try-engine.
Never push t3/try-engine and never merge sky/engine into t3/frontend.
Once Sky merges sky/engine into main, run git pull --rebase origin main on your branch instead.

GIT HABITS: only commit to t3/frontend.
Small commits with clear imperative messages.
Push with git push -u origin t3/frontend.
Never force-push.
Never commit node_modules, dist or .env files.

FINISH by reporting: which acceptance checks pass, which could not run yet and why, and anything in the API that did not match CLAUDE.md.
```
