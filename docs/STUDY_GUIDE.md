# LeakHunt - study guide and mock walkthrough

This is for rehearsing.
Read `docs/SYSTEM_REVIEW.md` first if you want the full picture, then use this to practise explaining it.
Every number and output below is real, taken from the seed data on `main`.

## 1. The 60-second story

Someone is stealing Dunder Mifflin's confidential sales data, and Michael suspects everyone.
LeakHunt watches company activity (logins, file opens, downloads, emails, USB copies) and does four jobs.
It scores suspicious behaviour into alerts, so the real leaks stand out from normal work.
It lets an analyst follow one person's activity around any alert.
It chains every event with SHA-256, so any edit to the log is detectable.
And it traces a leaked document back to the employee whose copy it was, even after copy-paste.
In the sample company it finds three planted leaks, ignores a decoy who works late, and proves the log was not touched.
Checkpoint 2 adds a fifth job: it reads received emails, flags phishing and impersonation, and shows that one impersonation email explains a leak that looked like an insider's.

## 2. Numbers to remember

| Fact | Value |
| --- | --- |
| Employees | 12 |
| Events | 297 over 1-14 Dec 2026 (123 logins, 60 file opens, 50 downloads, 38 sent emails, 24 received emails, 2 USB copies) |
| Alerts after a scan | 36: 26 from the leak rules (15 after-hours, 7 external email, 2 bulk download, 2 USB after download) and 10 from the phishing rules |
| Routes | 7 |
| Detection rules | 10: 4 leak rules and 6 phishing rules |
| Planted leaks | 3: Kevin (Thu 10 Dec), Ryan (Sat 12 Dec), Jim (Mon 14 Dec) |
| Planted phishing | 3: the boss in a hurry (Kevin, event #226), the helpdesk (Pam #152, Andy #153), the invoice (Oscar #279) |
| The decoy | Dwight, six alerts of 35, nothing leaves the building |
| Top scores | Ryan 90, then four 85s: Kevin, Jim, and the lookalike phish to Pam and Andy |
| Business hours | 07:00 to 19:00 UTC, Monday to Friday |
| Chain | SHA-256, first event links to 64 zeros |
| Fingerprint | 24-bit invisible mark plus 26 word pairs |
| Fingerprint false-alarm limit | 1%, measured 0.27% on random text |
| Tests | 116 backend, 12 frontend |

## 3. One leak, traced end to end (Jim)

Jim is a salesperson with a normal week until Monday 14 December.

1. **17:45 UTC.** Jim downloads `clients/client_list.csv`, 2.4 MB.
   This is event #296.
2. **17:52 UTC.** He copies the same file to a SanDisk USB drive.
   This is event #297.
3. Both events are stored with the chain links:

| Event | prev_hash | hash |
| --- | --- | --- |
| #295 (someone's file open) | `0181e316fc..` | `f9c2525736..` |
| #296 Jim's download | `f9c2525736..` | `52ca3a869a..` |
| #297 Jim's USB copy | `52ca3a869a..` | `9c62fd5549..` |

4. An analyst clicks **Run scan**.
   The backend reads all 297 events and runs every rule.
5. Two rules fire on Jim:

| Event | Rule | Score | Reason shown |
| --- | --- | --- | --- |
| #296 | `bulk_download` | 65 | jim downloaded clients/client_list.csv, a large file (2.4 MB). |
| #297 | `usb_after_download` | 85 | jim copied clients/client_list.csv to a USB drive 7 minutes after downloading it. |

6. The USB alert is the stronger one because the combination is the signal, not either step alone.
   Many people download files, but few copy the same file to a USB drive within minutes.
7. The analyst clicks the 85 alert.
   The timeline shows five events before and after #297 with that row highlighted, so the download seven minutes earlier is right there.
8. **Verify evidence** passes, which proves nobody edited these rows.
9. If someone changes #296 to say `clients/holiday_card_list.csv`, verification reports event 296 as the first broken link, and the timeline marks that row "Tampered".

The other two leaks follow the same pattern:

- **Kevin, Thu 10 Dec.** Six finance downloads between 19:30 and 19:46 (after hours, 55 each), the 5th triggers `bulk_download` at 75, and at 19:55 he copies `finance/q4_margins.xlsx` to USB, nine minutes after downloading it, for `usb_after_download` at 85.
  Three hours earlier a phishing email asked him for these files (next section).
- **Ryan, Sat 12 Dec.** He logs in at 23:00 and opens `finance/q4_margins.xlsx` at 23:05 (both 35, because of the hour), then at 23:40 emails 1.8 MB to `research@competitor-paper.example`, for `external_email` at 90, the highest score in the system.

## 3b. The phishing behind Kevin's leak (Checkpoint 2)

Kevin's Thursday evening looks like an insider leak, but his mailbox tells a different story.

1. **Thu 10 Dec, 16:20 UTC.** An email arrives for Kevin (event #226).
   It says it is from "Michael Scott", but the sender address is `michael.scott.dm@gmail-mail.example`, a free-mail account outside the company.
2. The body says Kevin should put the Q4 finance files on a USB drive and leave it on Michael's desk before 8pm, that it is urgent, and that he should not mention it to anyone.
3. The scan raises two alerts on that email: `display_name_spoof` at 80 (an outside sender using Michael Scott's name) and `urgent_request` at 50 (pressure plus an ask for files on a USB drive).
4. **19:30 to 19:55 UTC.** Kevin does exactly what the email asked, which is the burst and the USB copy that the leak rules flag.
5. The two checkpoints together change the conclusion: Kevin was manipulated, and the impersonator is the one to find.
6. The email's content digest is sealed inside event #226, so if anyone edits the message afterwards, Verify evidence names event 226.

The other two planted incidents:

- **Tue 8 Dec, the helpdesk (Pam #152, Andy #153).**
  "IT Helpdesk" writes from `support@dundermifflln.example`, one extra letter l.
  The link shows `https://dundermifflin.example/mail-reset` but really goes to `http://dundermifflln-login.example/reset`.
  Each of them gets `lookalike_domain` at 85, `suspicious_link` at 70 and `urgent_request` at 50.
- **Mon 14 Dec, the invoice (Oscar #279).**
  "Hammermill Accounts" sends invoice 4471, but replies are redirected to `collections@hammermill-pay.example` and the attachment is `Invoice_4471.pdf.exe`, a program dressed as a PDF.
  Oscar gets `reply_to_mismatch` at 60 and `risky_attachment` at 75.

## 4. Demo script (about 8 minutes)

Start the backend and the frontend first.

```powershell
cd backend; .\.venv\Scripts\Activate.ps1; uvicorn main:app --reload
```

```powershell
cd frontend; npm run dev
```

If an older database file exists, delete `backend\leakhunt.db` first, because the seed only fills an empty database.

| Time | Do | Say | You should see |
| --- | --- | --- | --- |
| 0:00 | Open http://localhost:5173 | "This is Dunder Mifflin's activity, 12 people, two weeks, 297 events. Nothing is flagged yet." | "No alerts yet. Click Run scan." |
| 0:30 | Click **Run scan** | "The rules engine reads every event and every email and scores them." | "36 alerts created" |
| 1:00 | Point at the order | "Highest score first. Ryan's 90 leads, then four 85s: two leaks and two phishing alerts." | Ryan 90, then Kevin, Jim, Pam and Andy at 85, then 80, 75s, 70s, 65, 60, 55s, 50s, 35s |
| 1:30 | Click Ryan's 90 | "A temp logs in at 23:00 on a Saturday, opens the margins file, and emails 1.8 MB to a competitor." | The timeline with the 23:40 email highlighted |
| 2:30 | Click Kevin's 85 | "Six finance files in sixteen minutes after hours, then a USB copy nine minutes later." | The burst, with the USB row highlighted |
| 3:30 | Click Jim's 85 | "Download at 17:45, USB at 17:52. Seven minutes." | The two events adjacent |
| 4:00 | Click one of Dwight's 35s | "Dwight works late a lot, and suspects everyone. The score stays low because nothing leaves, which is why he is not a suspect." | A 35 on a late login or file open, with no USB copy and no email to an outside address near it. The downloads nearby are small and in working hours, so they raise nothing |
| 4:30 | Click Kevin's 80, Name spoofing | "Three hours before those downloads, an email arrived saying it was from Michael. The address is a free-mail account, and it asks for exactly those files on a USB drive. Kevin was manipulated." | The email opens with From and the body highlighted, and two reasons listed |
| 5:30 | Click Pam's 85, Lookalike domain | "One extra letter in the sender's domain, and a link that says one address but goes to another." | From, the body and Links highlighted, three reasons |
| 6:15 | Click Oscar's 75, Risky attachment | "An invoice whose attachment is really a program, with replies redirected elsewhere." | Reply-To and Attachments highlighted |
| 7:00 | Click **Verify evidence** | "Every event and every email is sealed. This checks all of it." | "Evidence chain intact - 297 events verified" |
| 7:20 | Drop `backend\data\samples\leaked_copy_ryan.txt` on the panel | "This memo leaked. Each employee's copy carries an invisible mark and slightly different wording." | "Likely leaked by Ryan Howard", confidence 99%+ |
| 7:50 | Drop `leaked_copy_unmarked.txt` | "A document that never carried a mark is not blamed on anyone." | "No fingerprint found" |

**Optional: show tampering.**
Run this, then click Verify evidence again to see it name event 296:

```powershell
@'
import sqlite3
c = sqlite3.connect("backend/leakhunt.db")
c.execute("UPDATE event SET target = 'clients/holiday_card_list.csv' WHERE id = 296")
c.commit()
'@ | backend\.venv\Scripts\python.exe -
```

Restore it afterwards:

```powershell
@'
import sqlite3
c = sqlite3.connect("backend/leakhunt.db")
c.execute("UPDATE event SET target = 'clients/client_list.csv' WHERE id = 296")
c.commit()
'@ | backend\.venv\Scripts\python.exe -
```

**Optional: show email tampering.**
Edit Kevin's email, then click Verify evidence to see it name event 226.
Open that email (click Kevin's Name spoofing alert) and the panel shows a red notice that it no longer matches what was recorded, and its timeline row is marked Tampered:

```powershell
@'
import sqlite3
c = sqlite3.connect("backend/leakhunt.db")
c.execute("UPDATE email SET body = 'Kevin, please ignore my earlier note.' WHERE event_id = 226")
c.commit()
'@ | backend\.venv\Scripts\python.exe -
```

Restore the original text from the seed data:

```powershell
@'
import sqlite3
import sys
sys.path.insert(0, "backend")
from data.emails import build_received_emails
body = next(e.body for _, e in build_received_emails() if e.sender_address.startswith("michael.scott.dm"))
c = sqlite3.connect("backend/leakhunt.db")
c.execute("UPDATE email SET body = ? WHERE event_id = 226", (body,))
c.commit()
'@ | backend\.venv\Scripts\python.exe -
```

**If something fails.**

- Backend will not start: check nothing else is on port 8000, then delete `backend\leakhunt.db`.
- Frontend shows "Cannot reach the API": the backend is not running, or is on another port.
- Need to demo without the backend at all: put `VITE_USE_MOCK=true` in `frontend\.env.development.local`, restart the frontend, and open it with `?tampered=1` to show the broken-evidence state.

## 5. Mock judge Q&A

Practise answering each question out loud in under 30 seconds before reading the answer.

### The big picture

**1. What problem does LeakHunt solve?**
It finds and investigates internal data leaks: it flags suspicious behaviour, lets you follow the evidence, proves the log is untouched, and traces a leaked document to one person.

**2. Why four separate capabilities instead of one detector?**
They cover different stages of an investigation: spotting, understanding, trusting the evidence, and attributing the leak.
A detector alone gives you accusations with nothing to back them up.

**3. Who would use it?**
A security or compliance analyst.
The dashboard is built for one workflow: scan, pick an alert, read the surrounding activity, check the evidence, trace the document.

### Detection

**4. How does it decide something is suspicious?**
Four rules, each a plain function.
Each looks at one pattern (after-hours access, large or bursty downloads, a USB copy right after a download, email to outside domains) and gives it a score from 0 to 100 with a plain-English reason.

**5. Why those scores?**
They reflect how much each pattern suggests intent.
A late login alone is 35.
A USB copy within 30 minutes of downloading the same file is 85, because the combination is rare in normal work.

**6. Isn't Dwight working late a false positive?**
It is flagged, but at 35, because nothing leaves the building.
That is deliberate: the system distinguishes a worker who stays late from someone moving data out.

**7. What about false positives overall?**
The `external_email` rule flags six ordinary client emails at 50.
Normal behaviour scores 50 or less and real leaks 65 to 90, so ranking separates them, but real data would need threshold tuning.

**8. How would you add a new rule?**
Write one function that takes events and returns alerts, and add it to the `RULES` list.
Nothing else changes, and a test needs about ten lines.

**9. Why not machine learning?**
We had synthetic data and needed every alert to be explainable.
Each rule gives a reason an analyst can read and challenge.
An unexplained model score would be hard to defend, and with no real data it could not be validated.

### Evidence chain

**10. How does the tamper detection work?**
Each event stores a hash of its own content plus the previous event's hash.
Verification recomputes every hash in order.
If anything was edited, that event's hash no longer matches, and the check names the first event that fails.

**11. What if the attacker recomputes the hashes?**
If they rewrite the edited event's hash, the next event's link breaks.
If they rewrite every hash after it, they pass.
That is a known limit, and the fix is to store the latest hash somewhere the database administrator cannot write.

**12. Why not just use database permissions?**
Permissions stop edits but cannot prove none happened.
The chain gives anyone who has the data a way to check it independently.

**13. Why does the hash exclude the event id?**
The id only exists after the insert, but the hash must be computed before it.
Everything meaningful about the event is covered anyway.

**14. Is this a blockchain?**
No.
It borrows one idea, hash linking, but there is no network, no consensus and no mining.
It is a single tamper-evident log.

### Fingerprint

**15. How can you tell whose copy leaked?**
Each employee's copy has two marks derived from their id: an invisible code written as zero-width characters, and a fixed choice between synonyms such as big or large.
Reading either one points back to the employee.

**16. What if the leaker copies and pastes into Notepad?**
Line endings, trimmed spaces and Unicode normalisation do not remove the marks.
If an app strips the invisible characters, the word choices still remain, because they are ordinary text.

**17. How sure can you be?**
For the word choices, the confidence is one minus the chance that an unmarked document would match some employee by luck.
With 11 matching word pairs that chance is 0.6%.
We only answer if it is under 1%, and on random text it was fooled 0.27% of the time.

**18. How would someone defeat it?**
Retyping the document by hand changes the words, and paraphrasing removes the word choices.
A short excerpt may contain too few word pairs.
We would add more pairs and more layers to harden it.

**19. Why not store a fingerprint per employee in the database?**
Deriving it from the id means nothing to store, lose or leak.
The cost is that we cannot rotate it without invalidating old copies.

### Data and architecture

**20. Why SQLite?**
Zero setup for four people in a hackathon.
Setting `DATABASE_URL` switches to Neon Postgres with no code change, though we have not run against a live Postgres yet.

**21. Why one event table?**
One stream means one chain, one timeline and simple rules.
The cost is that `meta` is untyped JSON text.

**22. Why does a scan replace all alerts?**
It makes a scan repeatable: running it twice never doubles the alerts.
The cost is that alert ids change each time.

**23. How did four people build this in parallel?**
We agreed a contract first, covering the models, API shapes and rule scores, then each person worked on separate files.
We merged through pull requests with almost no conflicts.

### Frontend

**24. Why no UI library?**
It is a small dashboard, so plain React and CSS keep it fast to load and easy to change.
The pure logic is in one file with unit tests.

**25. What is mock mode for?**
The frontend can run with no backend, from data that is itself a valid chain with alerts the real rules produce.
That let the dashboard be built in parallel with the engine.

### Process

**26. Walk us through your commit history.**
Scaffold and contract first, then one pull request per capability: the engine, the seed data, the fingerprint and the dashboard.
After that, the status docs and Neon support, then Checkpoint 2: a contract first, then the email digests, the six rules, the seeded emails and the viewer.
Each step is a merge you can inspect.

**27. How do you know it works?**
116 backend tests and 12 frontend tests, lint and a build on every change, and a real startup check on the merged code: 12 employees, a valid 297-event chain with 24 sealed emails, and 36 alerts with the planted leaks and incidents on top.

### Checkpoint 2

**28. How does Checkpoint 2 extend Checkpoint 1?**
Received emails are events in the same chain, each with its content stored alongside and a digest of it sealed into the event.
Six new rules (spoofed names, lookalike domains, reply-to mismatches, deceptive links, urgent requests, risky attachments) produce ordinary alerts.
The same scan, alert list and timeline apply, and the dashboard can open the email with the flagged parts highlighted.

**29. What is the demo story?**
Kevin looks like the leaker in Checkpoint 1.
An email three hours before his downloads, from someone pretending to be Michael and asking for those exact files on a USB drive, shows he was manipulated.
Both checkpoints together find the real culprit.

**30. Can the emails themselves be tampered with?**
Not silently.
Each email's content digest is stored inside its event, which is in the chain, so editing a message breaks the evidence check.

### The hard ones

**31. What is the weakest part?**
The chain can be fully rewritten by someone who controls the database.
After that, the fingerprint on retyped documents, then the fact that thresholds are tuned to synthetic data.

**32. Would this work on real company data?**
The architecture would, because it is rule-based and explainable.
The thresholds, the business hours and the word pairs would need tuning, and we would add authentication, which this version does not have.

**33. What would you do with another week?**
Store the chain head externally, add authentication, test against live Postgres, add end-to-end browser tests, and make thresholds configurable per role.

### More on Checkpoint 2

**34. How do you spot a lookalike domain?**
A sender domain that is not ours but is within two character edits of ours (such as one extra letter), or that contains our brand name.
We compare the last two parts of the domain, so putting a subdomain in front does not help the attacker.

**35. Why can't I click the links in the email viewer?**
Emails are untrusted content.
The viewer shows the text a link displays and its real destination side by side as plain text, so you can see the deception without being able to follow it.

**36. How do you avoid flagging ordinary mail?**
Each rule needs a specific signal, and several need an outside sender.
The 20 ordinary emails in the seed (colleagues, and vendors with plain links and PDFs) raise no alerts, and a test pins that the three planted incidents raise exactly 10.

## 6. Whiteboard drills

Try each on paper before looking at the answer.

**Drill 1: score these events.**
Jim downloads a 2 MB file at 17:00 on a Monday, copies the same file to USB at 17:20, and emails 150 KB to `rival.example` at 20:00.

**Answer.** Three alerts.
The download is `bulk_download` at 65, because 2 MB is at least 1 MB.
The USB copy is `usb_after_download` at 85, because it is 20 minutes later and under 30.
The email is `external_email` at 70, because it is outside the company and at least 100 KB.
No `after_hours_access`: the USB copy at 17:20 is in business hours, and emails are not covered by that rule.

**Drill 2: what does verification return?**
A chain has events 1 to 4.
First, event 2's target is edited.
Then the attacker also recomputes event 2's hash.
Then they recompute events 2, 3 and 4.

**Answer.**
Edited only: `(False, 2)`, because event 2's stored hash no longer matches its content.
Event 2 rehashed: `(False, 3)`, because event 3's `prev_hash` still points at the old hash.
Events 2 to 4 all rehashed: `(True, None)`, which is the known limit.

**Drill 3: will the fingerprint answer?**
A leaked excerpt, with the invisible characters stripped, contains 10 distinct word pairs and matches one employee perfectly out of 12.
Does it answer?
What about 11 pairs?

**Answer.**
With 10 pairs the chance of a lucky match is 12 / 2^10 = 1.17%, over the 1% limit, so it returns "no fingerprint".
With 11 pairs it is 12 / 2^11 = 0.59%, so it answers with confidence about 99.4%.

**Drill 4: design a rule.**
Describe a rule that flags someone who emails a file to themselves outside the company.
Which fields would it need, and what would its false positives be?

**Answer (one possibility).**
It needs the `email` event's `target` and the sender's own personal address, so we would need a list of personal addresses per employee, which we do not model today.
False positives: people who forward work to a private account to work from home.
That is why the score should be modest unless the file is large or classified.

## 7. Self-quiz

Answers are at the end of this section.

1. What is the first event's `prev_hash`?
2. Which field is deliberately left out of the hash, and why?
3. How many alerts does a scan produce on the seed data?
4. Which rule gives the highest score, and for what?
5. Why is Dwight's score 35 and not higher?
6. What does `verify_chain` return when an event is edited?
7. How many invisible characters make up one fingerprint mark?
8. How many word pairs does the fingerprint use?
9. What chance of a false match do we accept for the word-choice layer?
10. What does `POST /scan` do to existing alerts?
11. What setting switches the database to Neon?
12. What is the frontend's mock mode for?
13. What new event kind does Checkpoint 2 add, and what does it mean?
14. How is an edited email caught?
15. Who looks like the leaker in Checkpoint 1, but is explained by Checkpoint 2?

**Answers.**
1. 64 zeros (`GENESIS_HASH`).
2. The `id`, because it only exists after the insert.
3. 36 (26 from the four leak rules and 10 from the six phishing rules).
4. `external_email`, at 90, for an email of 1 MB or more to an outside domain (Ryan's 1.8 MB to the competitor).
5. His activity is after hours but nothing is downloaded in bulk, copied to USB or sent outside.
6. `(False, first_broken_event_id)`.
7. 24 (one per bit of the code), repeated after every sentence.
8. 26.
9. Under 1%.
   Measured 0.27%.
10. Deletes them all and inserts the fresh set.
11. `DATABASE_URL`, in `backend/.env`.
12. Running and demoing the dashboard without the backend, with data that is a valid chain.
13. `email_received`: a message that arrived in an employee's mailbox.
14. Its content digest is stored in the event's `meta`, the event is in the chain, and verification recomputes the digest.
15. Kevin.

## 8. The commit-history story

| Step | What was added | Where to point |
| --- | --- | --- |
| 1 | Scaffold: FastAPI, models, stubs, a plain React page | commit "Initial scaffold" |
| 2 | The team contract (models, API shapes, rule scores) and ready-made prompts for teammates | the contract commits on `main` |
| 3 | The engine: hash chain, four rules, tests | pull request 1 |
| 4 | The sample company: 12 people, two weeks of events, three leaks and a decoy | pull request 2 |
| 5 | The fingerprint: invisible mark plus word choices | pull request 3 |
| 6 | The dashboard: alerts, timeline, file drop, verify, mock mode | pull request 4 |
| 7 | Status docs, then optional Neon Postgres | direct commits to `main` |
| 8 | Checkpoint 2 begins with a contract and the `Email` model | pull request 5 |
| 9 | The dashboard restyled in a minimal, restrained style | pull request 6 |
| 10 | Checkpoint 2 built: email digests, six phishing rules, seeded incidents, the email viewer | pull request 7 |

The thread to tell the judges: Checkpoint 1 built an investigation platform around one event stream and one chain.
Checkpoint 2 does not rebuild any of it.
It adds a new kind of event, a new table, and six more rules, and everything else carries over.

## 9. Glossary

| Term | Plain meaning |
| --- | --- |
| Event | One recorded action: a login, file open, download, email or USB copy |
| Alert | A rule's finding about one event, with a score and a reason |
| Rule | A function that reads events and produces alerts |
| Hash | A short fixed-length fingerprint of some data. Change the data and the hash changes completely |
| Hash chain | Events that each include the previous event's hash, so editing one breaks every later link |
| Tamper-evident | Edits cannot be prevented but can be detected |
| Fingerprint | A hidden per-employee mark in a document copy |
| Zero-width character | An invisible character that takes no space on screen |
| Significance | How unlikely a result is to happen by pure chance |
| Red herring | Someone who looks suspicious but is innocent (Dwight) |
| Lookalike domain | A web address that imitates another, such as `dundermifflln.example` |
| Impersonation | Pretending to be someone else, for example using Michael's name |
| Mock mode | Running the dashboard on built-in sample data, with no backend |
