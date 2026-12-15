# Changelog

Versions follow [docs/RELEASING.md](docs/RELEASING.md). Entries below the first tag are
summarised from `git log` and merged pull request titles on `master`; nothing else is claimed.

## Unreleased

## 1.1.0 - 2026-12-15

- Attendance: a failed EVA scan no longer marks the course's attendance run incomplete. A run that verified every entry (owner's log, 2026-12-15: 358 expected, 358 verified, 0 failed, 0 unmatched) was still marked incomplete with "EVA collection incomplete", so every later run re-checked the course from its start. Now only ordinary attendance decides whether a run is complete: an incomplete EVA scan, or EVA completions that match no roster row, write no EVA rows and are shown on the EVA status and in the run notes. Unmatched ordinary activity still keeps the run incomplete (new `AttendanceOutcome.activity_unmatched`).
- Attendance: the EVA activity is no longer scanned from the second day after the EVA (census) date (owner's ruling, 2026-12-15). Runs still scan on the day after it, so completions late on the census day are read once that day has closed (`eva_check.EVA_SCAN_GRACE_DAYS = 1`). After that, ordinary attendance continues without the EVA scan, and the no-attendance check still runs after a complete, full-range run, re-reading the census dates in MyColleges in place of the scan, so past-EVA students are still reported. If no verified EVA result was recorded before then, the EVA status reads incomplete with a warning to check the activity's completions in MyColleges. On the Take Attendance page, Change assignment, Detach assignment, Reset EVA results and Re-run EVA are disabled from that point, because no fresh scan would follow them. Covered by unit tests; not yet confirmed by a live run. Rollback: `git revert` the merge commit (no data or configuration change).

## 1.0.0 - 2026-12-05

First stable version (Christopher's call, 2026-12-05). The major number marks the move to stable. No change since 0.2.0-rc12 is known to stop older saved runs or exports from loading or to remove a grading mode or setting; no test was run for that as part of this release.

- Grading prompts: Greek and Cyrillic letters that look like Latin ones are folded to ASCII inside the fence around student text, only in words that also have an ASCII letter, before forged fence markers are removed (#581, issues #567 and #572). An injection spelled with such letters made the grading model give up or return an empty answer. In the A/B (run 47425951599, attempt 3) exam-grading went from 0.848 to 0.914 and grading from 0.838 to 0.890. In attempt 2 of that run the five look-alike cases went from 0 of 20 to 20 of 20 (PR #581 comment 7425336688). The required `prompt-eval/ab` check stayed red on the base-branch holdout rule, which cannot see a change that touches only dev-split cases; Christopher merged it over that check.
- Prompt eval: OpenRouter's in-flight-budget HTTP 402 ("given your current in-flight requests") is retried as a throttle instead of aborting the run as a spent account (#583, issue #582). Eval harness only; no grading path changes.
- Find student: searching by name is no longer a strict match. A single word now works (a first, middle or last name, or an initial), in any order and any case; Latin accents, apostrophes and periods are ignored, letters of other scripts (Cyrillic, Greek, CJK, `ø`, `ł`) are kept so those names are found by themselves, and a hyphenated name matches on either half. A search word matches a name part when it is the whole part, the start of it (so `jo` finds John and `m` finds a middle name or initial), or, for words of 4 or more letters, one letter off (`smyth` finds Smith, ranked lower). Before, a name needed two or more words, matched as case-sensitive substrings of the search text, so `Baker` found nothing and `john doe` missed `Doe, John`. With several words, students are ranked by how many words they match, and the page lists the best group first (a note says so when no student matches every word) and each group that matches fewer words in its own collapsed list (`N matching 2 of 3 words`). When nothing matches, an email or ID search says to check it and to use Refresh roster, and a name search keeps the shorter-words advice; a result with no full match is headed "closest matches". The search box takes at most 200 characters. Email and ID search are unchanged. Applies to `FindStudents.get_student_by_name` (now best match first) and the new `FindStudents.rank_students_by_name`; the page uses `search_groups`. Covered by unit tests on synthetic names; not yet confirmed on a real roster.
- Login follow-up (review of the change above, 2026-11-17): after the wait for MFA approval, `microsoft_login` now raises `TimeoutException: MFA was not approved within 120 s` when the number is still on screen. That wait returns quietly on timeout, so an unapproved prompt used to end in a "login complete" signal to the page and fail later at an unrelated step. `scripts/login_probe.py` no longer takes a screenshot, title or page inventory of an authenticated BrightSpace page (it records host and path only), because those pages can show student names and grades; its output folder is created with mode 0700; its docstring and help say that screenshots of Microsoft sign-in pages are not scrubbed and that `--fresh` and `--product` delete the Microsoft and BrightSpace cookies in the app's browser profile. Undo for the cookie delete: sign in once more and approve the MFA number. Rollback for the login change in the entry below (revert this follow-up first, then that one): `git revert bb62d986` (restores the single 5 s wait for the sign-in form, so the MFA-first timeout returns); no data or configuration change. Covered by unit tests; not yet confirmed by a live app run.
- Login: Microsoft sign-in no longer fails with `TimeoutException: Waiting for login screen presence` when Microsoft opens on the MFA number screen, which has no sign-in form. `microsoft_login` waited 5 s for the form header (`//div[@id='loginHeader']`), which that screen does not have, so the run failed before the Authenticator number was published and Take Attendance and Find Students never showed it. It now accepts either the form or the number screen, skips username and password entry when the number screen is already up, publishes the number to the page and waits for approval (the existing 120 s limit). The username and password steps moved unchanged into `_submit_microsoft_credentials`. Cause read from a live probe of the sign-in pages on 2026-11-17 (username, password and MFA-number locators all still matched; the form header is absent on the MFA screen) and from the owner's reported error. The probe reports hold account data and are not kept in the repository; the probe result and the error are owner-observed, with no artifact here. Covered by unit tests; not yet confirmed by a live app run after this change. New `scripts/login_probe.py` walks the sign-in flow one step at a time with generic locators, records which of the product's locators still match on each page, and prints INFRA, CREDENTIALS, MFA, DOM_CHANGED or LOGIN_OK (reports in `output/login_probe/`, gitignored; the password is never printed or written).
- Results report (`Results_Report.html`): styled like the app (CPCC colours, the app's Libre Franklin and Libre Baskerville fonts inlined as `data:` and allowed by `font-src data:`, underlined tabs, bordered metrics, table frames). The Output tab no longer overlaps the student list: the detail column has a zero minimum width and wide tables scroll inside their own frame. Each differing case is a collapsible block with the app's **Side by side | Unified** choice (side by side first, one choice for every case): the same rows as the app's `diff_view.align_rows`, built at report time inside the same size guard, in two panes that scroll together, up and down and sideways. The student list shows Student, Score, Errors (major / minor) and Output; level and status are in the student's detail. Checked in headless Chrome on an owner's report rebuilt locally (not kept): panes stayed level after a scroll (300/300 px down, 80/80 px across), Unified switched all 6 cases, no console errors; phone width (420 px) stacks the columns. That report grew from 2,212,400 to 3,857,736 bytes (17 students, 6 cases each). Side-by-side rows are capped at 50,000 per report (`MAX_REPORT_SIDE_ROWS`); later cases say so and show the unified diff. A missing font file falls back to system fonts instead of failing the page, and each build logs `Results report built: N bytes`.
- Grade Assignment, Hand back: the feedback ZIP now holds `Results_Report.html`, also offered as **Results report (.html)**. It is one static page to open later from disk, with the app closed: each student's score, feedback, criteria, errors with scoring notes and compiler output, requirement verdicts, output comparison (input, expected, student output, diff) and code, with **Run in OneCompiler** per student (sends that student's code only on the click). It never regrades or calls a model. Opening it from disk and running code through OneCompiler was checked in headless Chrome with synthetic data (2026-11-11); Safari and Firefox are not checked. Saved runs now also keep the run's previewable source files as `<run_key>.submissions.zip` beside the results file (owner-only, same 20-run pruning, never on Streamlit Community Cloud), so the Code tab and the report still show code after a restart (decision 2B). Plan: `docs/plans/static-results-report.md`.
- BrightSpace write-back (assignment): three fixes from a live full-class run on Project 3 (2026-11-11). (1) The typed (buffered) grade was lost for some learners: each rubric click makes D2L recompute the overall grade asynchronously, which can land after the score is typed, so a draft kept the rubric-derived grade (or a blank) and the report still said "saved as draft". The write now waits for the overall grade to settle, re-reads it after Save Draft and retypes and saves again (up to twice), and a draft saved without the typed score is reported as such (`score_written` stays unset, the note says to fix it by hand). A read-only spot check of the run found 19 of 20 drafts at earned + 6 points (20% of 30) and 1 blank. (2) Learners are matched to grade items by BrightSpace user id first and by name second (the join the attendance code uses); 20 of 20 submission folders carried a user id that was on the page and agreed with the name match. The grader's key is still a bare name, so in the app the name path decides until the key carries the id. (3) The bulk "Add Feedback Files" import attached nothing for the whole class while reporting success. BrightSpace only matches a ZIP laid out like its own download: folders `<userId>-<dropboxId> - <name>/` at the root. Observed live on one learner with a throwaway file (draft only; owner's run): the download's full folder name and the folder without the date attached; the id alone opened a "Distribute Feedback" prompt (`Identifiers were not found on these files`); the grader's bare-name folders attached nothing. The ZIP is now built that way (user id from the learner's page, dropbox id from `db=`, `Feedback.docx` inside), the import waits for "Processing Extracted Files" to finish and fails on an error or that prompt, and each learner's page is checked for `Feedback.docx` after the import. The product path was run live for one learner (score write stubbed): matched 1 of 1, `Feedback.docx` attached, 0 missing. Not yet run live for a whole class. The live figures above are from the owner's run; the raw logs hold student data, so no artifact is kept in this public repo. Format, evidence and rules: `docs/BRIGHTSPACE_AUTOMATION_HANDOFF.md`; pinned by `tests/unit/test_bulk_feedback_zip_format.py`.
- Deployment: `requirements.txt` is no longer tracked on `master`; `poetry.lock` is the only dependency file there. The new **Deploy release** workflow (`deploy-release.yml`, run by hand with a tag) moves `release` to the tag plus one commit that adds `requirements.txt` generated by `export_requirements.sh`, so Streamlit Community Cloud still installs from `requirements.txt`. Dependabot bumped the tracked copy on its own, out of step with `poetry.lock`, which failed CI on PRs #524, #543 and #555. CI now fails if `requirements.txt` is tracked and checks that the export still works. Deploy and rollback steps in `docs/RELEASING.md` use the workflow. The devcontainer installs the app with `pip install -e .` instead of `requirements.txt`.
- Dependabot: `dependabot-ci-autofix.yml` is removed. Its `@copilot` comments came from `github-actions[bot]`, and Copilot only responds to people with write access, so none started a fix. The new `dependabot-triage.yml` runs after CI and CodeQL: a red Dependabot PR gets the `agent-ready` label (removed once green), and a major bump or red PR gets one comment, edited in place, with a fixed-rule verdict (MERGE, MERGE AFTER SMOKE, HOLD or WAIT), the packages, the checks and the open security advisories it fixes, read with the `vulnerability-alerts: read` token permission; a refused lookup is shown in the comment (`scripts/dependabot_recommendation.py`). The "major version update" comment in `dependabot-auto-merge.yml` is replaced by it.

## 0.2.0-rc12 - 2026-11-11

- Attendance: BrightSpace activity is now tied to MyColleges students by id, never by name text. Name matching failed on 2026-11-10 (0 of 47 entries matched on one course, from the owner's run log, no repo artifact) and could in principle pair the wrong student, so the owner ruled a student mismatch unacceptable. Per course the app now reads the BrightSpace classlist (Course > Roster > Classlist, largest page size, names, Org Defined ID, role) once per run, into memory only. Each assignment learner row (its `feedback,<userId>` link) and quiz attempt row (the user id inside its attempt link, decoded strictly) carries the BrightSpace user id that picks the classlist row, whose Org Defined ID is the MyColleges roster id. There is no name-only fallback: a row with no readable user id, two different user ids, a user id not on the classlist, a name that disagrees with its user id, or an unreadable, inconsistent or possibly paged classlist is never written and keeps the course incomplete (`classlist not read`, `N completion row(s) could not be tied to a classlist student`; for EVA, `student_not_in_classlist`). `MyColleges._match_student_id` now takes an Org Defined ID (6 to 9 digits) and matches the roster by id only. The name/id table is never written to disk, pickled or logged; it is dropped when collection ends, also on failure, together with the log redactor's copy (new `forget_students`), and learners are registered under an alias keyed by the Org Defined ID (new `alias_key` and `tokens` arguments of `register_student`). The two log lines that printed the last three digits of a student id now print the alias. Page shapes and counts come from a read-only probe by the owner's Mac worker on 2026-11-10 (no repo artifact): `/d2l/lms/classlist/classlist.d2l?ou=<id>` shows `Org Defined ID` by default; 26 of 26 activity user ids were on the classlist and 26 of 26 classlist Org Defined IDs equalled the MyColleges roster ids; the quiz link's id route depends on D2L's link encoding. Not yet confirmed by a live run after this change.

- Attendance: every BrightSpace activity entry of one course went unmatched against the MyColleges roster (47 of 47, nothing written) after the per-user table fix, because the learner cell holds the name on its first line and extra text on the next lines, and the reader returned all of it as the name; the roster match needs every word of the name. The reader now takes only the first non-empty line of the learner cell, and the roster match now compares whole words only (punctuation such as the comma in `Last, First` is ignored and a hyphenated name stays one word, so `Anne Smith` never matches `Smith-Jones, Anne-Marie`) and refuses a name without two words of two or more letters. A substring such as `Lee` inside `Leeson` no longer picks a student: before, a single substring hit was accepted, so an absent student could have been marked on a different one. From the owner's run log and the Mac worker's read-only probe (masked shapes, no repo artifact): the name string had three lines (a `Last, First` line and two extra lines), the quiz names were clean `First Last` and matched 5 of 5, and the roster read returned 26 rows whose text starts `Last, First M.` and the id. Not yet confirmed by a live run after this change.

- Attendance: an assignment whose per-user table gives a learner more than one date row (several files or a resubmission) was reported incomplete (`completion_row_missing_student`, 0 rows read), because the learner's name was used up by the first date row. The name now stays for every date row under the learner row until the next learner row; a date row with no learner row above it still raises. In an owner-run attendance check (2026-11-10, owner's export and the Mac worker's read-only probe, no repo artifact) 8 of 12 assignments of one course failed this way and 4 read complete (the quiz read complete too); `d2l_isfromtab=1` on the per-user URL made no difference to the table. Not yet confirmed by a live run after this change.

- Attendance: the per-user Submissions table still raised `completion_row_malformed` on the live page after the table-choice fix, because its learner row has one `td` (a checkbox) and the learner name sits in the row's `th`, and the reader only looked at `td` cells. For that table the name is now read from the learner row's single `th`. Header rows with several `th` (body headers) are skipped, and a grid with no `thead` now takes its column positions from a body header row, so the quiz attempts grid (`Attempt | Learner | Completed | ...`) is read. The table XPaths also accept a `Learner` header; without it the quiz attempts table was never found (`results_table_missing`). Because that XPath also matches every layout table that merely contains the grid, the reader now prefers the match whose own header cells name the learner (log: `per-user summary not found (own header)`). Pagination: after the per-page select is set to its largest value the code now checks that the select actually holds it, and when the page has no pager (BrightSpace draws none when everything fits) a table with fewer rows than that size is accepted as the full result set instead of raising `pagination_control_missing`. A table at or above that size, or a select that did not take the maximum, still raises. Reported by the owner's Mac worker (22 of 22 rows read, then `pagination_control_missing`); the owner's Mac worker then reported a live read-only run at 918d969 (no repo artifact): the assignment read 22 rows with `No pager: 49 table rows is below the verified page size 200`. On the quiz attempts grid the per-page select sits outside `OverviewGrid`, so the quiz select lookup now falls back to any per-page select; the same worker run read 5 rows there (`No pager: 6 table rows is below the verified page size 200`). Later changes were not re-run live: the page size counts as verified only when every visible per-page select, found again after the change, holds the maximum; the Next-control match ignores letter case; and a page with a visible pager-like control that the Next match missed (a label such as `Next`, a `d2l-pager` element, or a pager/pagination-classed element outside the results table), or whose text says more results exist (`Page 1 of 3`, `1 - 20 of 49`), is not accepted as complete. The row shapes come from a read-only probe on the live page reported by the owner's Mac worker (no repo artifact); the fix is covered by unit tests built on those shapes. The live runs were read-only; a writing attendance run has not been verified.

- Prompt eval: opt-in workflow wiring for record-and-replay (issue #406 step 4; off unless the repository variable `PROMPT_EVAL_REPLAY` is `report` or `on`, so nothing changes until the owner sets it). A new master job `record-raw` re-runs each suite a push runs once more (no judges, a second paid run) and saves the raw answers per suite as the artifact `prompt-eval-raw-<run id>` after a `pii_guard` scan and a size cap (20480 KB, a placeholder, not measured). On a request-identical PR the `detect` job replays the PR's code on the newest such record that is in the base's history, with no key and no network. `report` prints the per-suite result in the PR comment only; `on` also turns the fast path off unless every suite replays identically, so the paid A/B runs. Replay can only make the check stricter. Not yet run on a real master push: no recorded artifact exists, so the size cap and the first replay are unverified. Unit tests cover the switch, the key-free PR side, the fast-path decision table and the replay step against stubs.
- Prompt eval: tools for record-and-replay of the A/B base side's raw model answers (issue #406, steps 1 to 3 and 5 of 5; the workflow wiring, step 4, is not done, so no workflow uses them). New `model_eval/record_replay.py` has `RawResponseStore` (raw completion bodies, one JSON file per request hash, deterministic bytes, ordered per repeat) and `ReplayTransport` (answers a request from the store with no network call, and fails closed on a miss). `request_capture.request_key` is the existing request hash, extracted so both use one definition; its value is unchanged. Not wired into the runner or any workflow, so nothing in the A/B changes. Plan: `docs/plans/prompt-eval-record-replay.md`. Step 2 adds the capture side: `RecordingClient` forwards to the real client and saves each raw completion by request key, and `suite run` records into the directory named by `CQC_EVAL_RECORD_RAW` (unset by default, so nothing is recorded). Recording refuses unless every suite reads only the synthetic, `pii_guard`-clean datasets under `evals/datasets`, and refuses when batch mode is on. Step 3 adds the replay side, an opt-in `prompt-ab-replay --suites ... --ab-dir ... --out ...` command (not run by any workflow yet): it runs the head's suites on the recorded answers through `ReplayTransport` and compares each case's output exactly with the base's (repeats as a sorted group). It writes `replay.json` and exits 0 when every case is identical, 3 when any case differs (the full A/B must run) and 4 when the replay is unusable (no store or base output, a miss, a recorded answer never asked for, a head dataset whose cases differ from the base run's, a format mismatch, batch mode, a dataset that is not fixtures-only, or any error; replay runs without a spend cap because it makes no paid call); only `identical` can ever count as a pass. Recording now refuses a directory that already holds recorded answers and prints the directory when it is on.
- Attendance: the assignment results reader now picks the per-user Submissions table by its summary (`List of users and the submissions...`) instead of the first table the XPath matches. The XPath also matches any table with a User, Name or Student header, so a layout or filter table earlier on the page could be read instead. That is the suspected cause of `completion_row_malformed` on every assignment in a live run; it is not yet confirmed on the live page. When no table has that summary the first match is used, as before.

- Eval batch mode: the owner's 2026-10-25 live probe (reported; no repo artifact) accepted the plain model id, `max_completion_tokens`, `session_id` and
  `json_schema`; the batch API reports no per-item cost, so each batched row is now priced from its own usage tokens
  (batch price when published, else the sync price times 0.5, labelled estimated; `cost_method` per row) and
  cross-checked against the batch-level cost. Reports flag "effort not proven honoured in batch". Deadlines unchanged.
- Attendance: assignment results are read correctly from the per-user Submissions view. Its table has the headers `Learner | Submission Date | Delete` and lists each learner on two rows (a name row, then a date row), so the collector reported the assignment as incomplete (`completion_headers_unrecognized`, or `completion_row_missing_student`) and found no student results. `Submission Date` is now a recognized date header, a name row is paired with the date row right after it (only for that table, identified by its `summary`), and the fallback cells are name 1 and date 2. Other tables keep the strict rules.

## 0.2.0-rc11 - 2026-10-28

- OneCompiler runner filenames replace whitespace with underscores for C++, C, Java, Python, and C# submissions. Matching quoted C/C++ includes follow renamed submitted headers; original submissions and other student code errors are preserved.

## 0.2.0-rc10 - 2026-10-27

- Streamlit Community Cloud now installs the local `src`-layout application from the uv-backed requirements manifest, preserving the faster dependency install while preventing startup import failures.
- Attendance now collects through today while keeping the current day open for the next run.
  Added custom recovery dates, historical EVA re-runs after census, assignment change/detach/reset
  controls, and evidence-based reconciliation that preserves unrelated attendance. Incomplete
  collection and uncertain historical records no longer produce definitive missing-EVA results.
  See [Attendance and EVA recovery](docs/attendance-eva-recovery.md).
- Attendance recovery now accepts an inclusive start and end date. Assignment collection opens
  the per-user submissions view directly; quiz collection retries through the Attempts page when
  attempt logs do not load. The run page shows each activity's source/results links, view, pages,
  rows, and collection error. Bounded runs leave out-of-range SIS work pending and cannot move the
  course checkpoint across an unprocessed gap.

## 0.2.0-rc9 - 2026-10-26

- Streamlit dependency install: removed the textract wrapper and its unused 27-package parser closure. DOCX extraction now uses docx2txt after the existing table-to-JSON conversion; xlrd remains explicit for pandas `.xls` support. Added a generated Poetry-exported `requirements.txt` for Community Cloud's uv-backed installer, checked for freshness in CI. Selenium/Chromium and both PDF libraries remain because the app uses them.
- Prompt A/B concurrency: each suite side now starts with every call in flight at once (ceiling = the call
  count, at most 512; was 64, hard cap 256) and judges the same, capped at the judge call count.
  `CQC_AB_MAX_CONCURRENCY`, `CQC_AB_JUDGE_CONCURRENCY` and the start setting still cap lower; the 429/timeout
  backoff and the first-account-limit abort are unchanged. A file-descriptor check lowers the ceiling if the
  process limit would not allow it. The first window is not ramped: up to 512 requests per side (about 1024 with the
  base) leave at once; a 429 burst is absorbed by halving plus jittered retries. Rollback: set
  `CQC_AB_MAX_CONCURRENCY=64` and `CQC_AB_JUDGE_CONCURRENCY=16`. Cost is unchanged; the spend rate rises.
- CI: the `dispatch` and `dispatch-report` jobs of Prompt Evaluation moved to `prompt-eval-dispatch.yml` (workflow
  "Prompt Evaluation (dispatch)", the Run workflow button) and `merge-queue` to `prompt-eval-merge-queue.yml`, so they stop
  showing as skipped checks on pull requests. `prompt-eval/ab` is unchanged. `estimate`, `rescore` and `report` gained a
  20-minute timeout.
- Eval batch mode: a request sent the ordinary way inside a batch group (the fallback after a failed batch, a group
  below the minimum, a re-send after the deadline) now keeps the normal request timeout instead of the raised
  `CQC_LLM_TIMEOUT` (deadline + 600 s). Docs: the eval OpenRouter keys belong to a ZDR-off workspace; production and
  grading keys stay ZDR-on and never batch.
- Eval batch mode is now scheduled-only: with `CQC_EVAL_BATCH=1` batching runs only when `GITHUB_EVENT_NAME=schedule`
  (the weekly Model Evaluation) or `CQC_EVAL_BATCH_FORCE=1`; pull-request, push, dispatch, merge-queue and local runs
  are sync so active sessions are not blocked for up to 45 minutes per batch (`CQC_EVAL_BATCH_DEADLINE_S` default 2700 s), plus the time of any sync fallback. The decision is logged once per process.
  No workflow file changed.
- Dependencies: removed unused packages: langchain-community, langchain-openai, onnxruntime, os-env, datetime,
  chromium, tabulate, pandas-stubs, jupyter, setuptools, grandalf, and the test/e2e plugins pytest-watcher,
  pytest-profiling, pytest-timeout, pytest-playwright; also dropped the direct pins on protobuf, six and
  typing-extensions (still installed as dependencies of streamlit and others). `poetry.lock` drops 103 packages
  (104 entries), adds none, bumps none. Declares pydantic `>=2.12,<3`, requests, urllib3 and (tests) python-dotenv.
  `watchdog` moves to a new optional `dev` group: on macOS Streamlit does not require it, so use
  `poetry install --with dev,test` there for fast reload. After pulling, run `poetry install --with test --sync` (list every group or extra you use, since `--sync` removes the rest).
- Pydantic v2: removed the v1 `.dict()` fallback in `openai_debug.py`; added an AST guard against v1 APIs
  (`tests/unit/test_pydantic_v2_only.py`) and an import smoke test for `pydantic.v1` (xfail until PR-2).

## 0.2.0-rc8 - 2026-10-25

Prerelease, on top of 0.2.0-rc7. Flowgorithm grading no longer sends the file name to the model: the app checks the
file name locally and sends two facts instead. The preprocessing-digest prompt fences the student code. The eval
workflows turn on OpenRouter Batch API mode. Five pull requests are listed; #479 was replaced by #481 before release
and its alias behaviour is not in rc8.

Upgrade notes:

1. Flowgorithm file name (privacy and grading fairness). Before rc8 (rc6 and rc7) the real Flowgorithm file name was
   sent to the model. rc8 stops that. The `flowgorithm-grade` prompt goes from version 2 to 3. The app reads the real
   file name locally and sends two facts: whether the name contains a lab number (yes, no or unknown) and whether it
   contains a name (yes, no or unknown). The two default Flowgorithm file-name rubric criteria ("Failure to include
   student name as part of Flowgorithm file" and "Failure to include Flowgorithm lab number as part of Flowgorithm
   file name") are decided only by those facts: yes is not deducted, no is deducted, and unknown never deducts
   (lenient). Any other file-name criterion (extension, format, capitalization) cannot be judged and is never
   deducted. The rubric page shows this caption: "File-name criteria are checked by a lenient local test: any word
   counts as a name, any number as the lab number; unknown is never deducted. The file name itself is not sent to
   the model." For instructors: any word that is not a stopword counts as a name (yes); a name made only of
   stopwords such as "lab", or only of initials, reads unknown; neither is deducted, so name-criterion deductions will be
   rare. Spelled-out and roman lab numbers (Lab_Three, LabII) now read as a lab number. rc8 is not fully name-free:
   see #480 under "Not included".
2. Re-grading. The Flowgorithm results key (`_flowgorithm_key` in `grade_assignment.py`) is built from the
   instructions, rubric, points, model and file names and sizes; it does not contain the prompt version, and
   Flowgorithm results are kept only in the Streamlit session. So no saved result is invalidated; a new session or
   a restart grades with prompt v3. Restart the app after pulling so a long-lived session does not keep serving a v2 result.
   Grades already returned are not touched.
3. Digest prompt. `preprocessing-digest` goes from version 1 to 2: the student code goes last in the user message
   inside a per-call fence, so text in a submission cannot pose as an instruction (injection hardening). It is used
   only for oversized exam submissions. Output format and schema are unchanged. Checked in `grading_run_key.py` and
   `grade_assignment.py`: the digest version is in no run key (the only prompt tag in a run key is `rubric-grading`),
   so neither this change nor a rollback invalidates saved runs.
4. Evaluation dataset. `flowgorithm-grade` moves to dataset v2 (28 cases; the first 24 rows are byte-identical to v1).
   v1 stays frozen as the October calibration baseline; `model_policy.json` is unchanged.
5. Eval workflows (maintainer; no app or grading change). #469 adds OpenRouter Batch API mode for prompt and model
   evals, off by default in code (`CQC_EVAL_BATCH` defaults to `0`; turning it on also needs
   `CQC_EVAL_BATCH_ALLOW_RETENTION=1`, otherwise the run aborts before any paid call). The same PR sets
   `CQC_EVAL_BATCH: "1"` and `CQC_EVAL_BATCH_ALLOW_RETENTION: "1"` in the paid steps of `prompt-eval.yml` (A/B,
   record and dispatch runs) and `model-eval.yml` (evaluation and cross-suite runs), so those workflows now use batch
   mode on the synthetic datasets, with 30-day provider retention accepted by the owner (per the PR). Nothing outside
   `src/cqc_cpcc/model_eval` imports the batch module.

The Flowgorithm file-name exposure that existed on `master` between #479 and #481 (an alias in the prompt that left
the model with no name and no lab number) is not in any release: rc7 (`43ed95b`) was cut before #479 (`d95ca06`),
which `git merge-base --is-ancestor` confirms. No pyproject, `poetry.lock` or `docker/` change is in any of the five
PRs (checked against the rc7 commit; the only pyproject change is this version bump), so no `poetry install` or
sandbox rebuild is needed to move between rc7 and rc8.

Not included (unmerged, each checked with `gh pr view`; next step for each: planned for the next rc):
- #477 (draft, parked): its cost saving was not proven by the A/B.
- #480 (open): rc8 may still send author attributes inside the Flowgorithm file body to the model until #480 merges;
  rc8 is not fully name-free.
- #482 (open): the `flowgorithm-grade` and `project-feedback` prompts do not have the nonce fence in rc8.

Rollback to rc7 (maintainer only; documented, not run here; see "Roll back" in [docs/RELEASING.md](docs/RELEASING.md)):
`git push --force origin 'v0.2.0-rc7^{commit}:refs/heads/release'`. Verify the release branch moved:
`git ls-remote origin refs/heads/release` should print `43ed95ba0395f1f81b29b255909faa4ad6329a42`, and the app shows
the version string from `pyproject.toml`. After a rollback, `flowgorithm-grade` is back to version 2 and rc7 sends the
real file name to the model again; `preprocessing-digest` is back to version 1 (unfenced). Rolling back the code does
not touch the eval workflows on `master`: to turn batch mode off, set `CQC_EVAL_BATCH` to `"0"` (or delete both
batch lines) in the five workflow steps, or revert #469; that is a `.github` edit the owner makes.

- Digest prompt: the student code in `preprocessing-digest` now sits last in the user message inside the per-call fence (prompt 1 to 2). Merge `e9d30d3`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/476
- Privacy: Flowgorithm grading sends a neutral alias instead of the file name. Replaced by #481 before release; not in rc8. Merge `d95ca06`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/479
- Flowgorithm grading fairness fix: the file name is not sent; two app-checked facts (lab number, name) are sent instead and decide the two default file-name criteria (`flowgorithm-grade` 2 to 3); the rubric page shows a caption saying so. Merge `ba33dd0`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/481
- Flowgorithm: the lab-number fact reads spelled-out and roman numbers (Lab_Three, LabII); `flowgorithm-grade` eval dataset v2 (28 cases, adds file-name cases and a report-only `file_name_deductions` grader). Merge `06149b4`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/483
- Evaluation: OpenRouter Batch API mode for prompt and model evals, off by default in code, switched on in the paid eval workflow steps. Eval tooling and workflow files only. Merge `99adfe5`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/469

## 0.2.0-rc7 - 2026-10-25

Prerelease, on top of 0.2.0-rc6. Changes how rubric grading prompts are built (system and user messages, the
submission inside a fence, rubric-grading prompt v4.1), moves the Output-check sandbox to JDK 25, and puts the
pymupdf dependency back on 1.x. Exam grading gets the system/user split and fenced submission of #446
(`exam-grading` v3) but not the v4.1 rewrite.

Upgrading from rc6 (two steps):

1. Run `poetry install` after pulling. It moves pymupdf from 2.0 (rc5 and rc6) to 1.28.2 on every machine, not
   only Intel Macs (where 2.0 had no wheel and the install failed). PDF extraction is unchanged.
2. Rebuild the Output-check sandbox image once, from the rc7 checkout:
   `docker build -t cpcc_task_automation/exec-runner:2 docker/exec-runner`. Until then Output check shows
   "exec-runner image is not built" with a **Build image** button. Grading with the output check off needs
   no image.

Re-grading: the grading run key contains the `rubric-grading` prompt tag (`id@version`), and rc7 changes that
version (2 to 4 in the prompt registry). A run saved under rc6 is therefore not reused: the same inputs
under rc7 call the model again, at normal cost. Grades already returned and saved runs are not touched. The
`exam-grading` version is not part of the run key (the key carries only the `rubric-grading` tag). The v4.1 label
is the revision of the prompt text; the registry's integer for it is 4, because v4 was never released. After a
rollback to rc6 the rc6 prompt tag gives a different key, so a run saved under rc7 is not reused there either.

Rollback to rc6 (maintainer only; see "Roll back" in [docs/RELEASING.md](docs/RELEASING.md)): rc6 expects the
sandbox image `cpcc_task_automation/exec-runner:1`. Rebuild it from an rc6 checkout (`git checkout v0.2.0-rc6`,
not from rc7, whose Dockerfile builds JDK 25): `docker build -t cpcc_task_automation/exec-runner:1 docker/exec-runner`.
Run `poetry install` after the rollback; it brings pymupdf 2.0 back (and the Intel Mac install failure).

Cache switches. These are separate and have opposite defaults.
- Grading, OFF by default, on only for the values `1`, `true`, `on`, `yes` (any case): `CQC_PROMPT_CACHE_KEY`
  (rubric calls send OpenRouter `session_id`) and `CQC_GRADING_WARM_FIRST` (the first student is graded alone,
  then the rest).
- Evaluation tooling only, ON by default: `CQC_EVAL_SESSION_ID` and `CQC_EVAL_WARM_FIRST`; set either to `0`
  (or `off`, `false`, `no`) to turn it off. They do not affect the app's grading calls.

Not in this release: the OpenRouter Batch API mode for evals (https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/469, open, not merged). No action needed: Batch
API mode is absent in rc7 (it is not on `master`), and the eval flow is unchanged.

- Rubric grading: the prompt is split into a system message and a user message, and the student submission is
  sent inside a per-call fence (PR 19b); also applied to exam grading; prompts `rubric-grading` and `exam-grading` 2 to 3. Merge `b7df7bb`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/446
- Rubric grading prompt v4.1 (`rubric-grading` registry version 4; v4 was never released): shorter, plainer
  system message, feedback caps restored, static material first so it can be cached. Exam grading takes no v4.1 change
  (`exam-grading` stays at v3). Optional levers, both off by default: `CQC_PROMPT_CACHE_KEY` (sends
  OpenRouter `session_id`) and `CQC_GRADING_WARM_FIRST` (grades the first student alone, then the rest). Adds
  `docs/PROMPT_GUIDELINES.md`. Merge `912bfac`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/464
- Sandbox: the exec-runner image moves from eclipse-temurin 21 to 25 (image tag `:2`, supersedes #438). CI host
  Java (`actions/setup-java` in `model-eval.yml` and `prompt-eval.yml`) moves to 25 too. REBUILD REQUIRED:
  `docker build -t cpcc_task_automation/exec-runner:2 docker/exec-runner`. Until you rebuild, Output check shows "exec-runner image is not built" with a **Build image** button (the `:2` tag does not exist yet; "exec-runner image out of date, rebuild" appears only when a `:2` image carries the wrong version label). Java compile checks run in this image, so they now use JDK 25; the host `javac` fallback (used only when the sandbox is unavailable or `CQC_EXECUTION=off`) is not changed by this entry, and the CI change affects only the eval workflows. Cleanup tip, only if you will not roll back to rc6: `docker rmi cpcc_task_automation/exec-runner:1` (unused by rc7; frees disk). Merge `6c37acc`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/459
- Dependency: pymupdf pinned back below 2 (`pymupdf = "^1"`, locked at 1.28.2), reverting #441. pymupdf 2.0 has no macOS x86_64 wheel, so `poetry install` failed on an Intel Mac. The rc5 and rc6 warnings about pymupdf 2.0 stay as history; the Dependabot ignore for semver-major pymupdf bumps (#445) is unchanged. Merge `218996f`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/468
- Evaluation: eval runs send OpenRouter `session_id` and grade one case per shared prompt first (warm-first), and
  records and the A/B report gain cached, cache-write and reasoning token stats. `CQC_EVAL_SESSION_ID=0` and
  `CQC_EVAL_WARM_FIRST=0` turn it off. Eval tooling only; grading is unchanged. Merge `cbe62b7`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/463
- Evaluation: the run stops on the first account-limit error (HTTP 402, or 403 naming an exceeded limit) instead
  of scoring every remaining call as a failure. Eval tooling only. Merge `a684e8c`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/466
- Evaluation: a saved baseline is not reused when more than 20% of its calls failed or any hit the account limit;
  such a suite shows `stale (failed calls)` in the status. Eval tooling only. Merge `31adb58`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/470
- Evaluation: `_secret_env_values` no longer crashes when an environment variable is removed during iteration. Eval tooling only. Merge `c67e411`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/472
- CI: the prompt-eval and model-eval reports show when a run was aborted on the account limit. Workflow files only. Merge `0b318b5`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/467
- Docs: maintainer review guide refreshed (rc6 status, v4.1 A/B record, harness fixes, record-job re-record confirmed). Merges `7fca1e7` (https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/465), `a843792` (https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/473) and `cfbbef5` (https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/474, record-job re-record confirmed).

## 0.2.0-rc6 - 2026-10-24

Prerelease, on top of 0.2.0-rc5. Adds the Results "Solution" tab and a code-runner page, and fixes how the
evaluation tooling counts the cost of retried calls and handles a truncated model call. Grading prompts and
scoring are unchanged, so with the output check off, scores match rc5.

What to check (about 10 minutes, synthetic submissions from `evals/datasets` only, never real student work):

1. Grade one synthetic case with the output check off. Expected: the same score and level as an rc5 run of
   that case. Get the baseline from a run you saved under rc5, or from `git checkout v0.2.0-rc5` in a second
   copy. The model is not deterministic, so a one-level difference between two runs is not a failure; what must
   not change is that grading works and no Output column appears.
2. Open Results. Expected: the tabs read Students, Solution, Hand back, Write to BrightSpace.
3. Only if Docker is installed and running (steps 3 to 8 of "Ten-minute operator check" in
   [docs/execution-gate.md](docs/execution-gate.md)): the sandbox image is built, in Setup you added a synthetic
   solution and test cases, pressed "Run solution on these inputs", turned the output check on and graded the
   case; results saving must be on (it is not on Streamlit Community Cloud). Then open the Solution tab, run
   the solution on one case, and press "Open in new tab". Expected: the code-runner page shows the solution
   and its output and no student name or score.
4. On Streamlit Community Cloud, or locally with `CQC_EXECUTION=off` in `.env` and a restart. Expected: the
   Solution tab shows the solution code and, under "Run locally", the notice "Output check runs programs in a
   local Docker sandbox and is not available here."; there is no Run locally button and no "Open in new tab"
   button; a caption reads "Open in new tab is not offered until the sandbox is ready." (or, where results are
   not saved, "Open in new tab is not offered because results are kept for this session only here."). To check
   the page itself, open `code_runner?run=` followed by 64 hex characters by hand: expected, only the same
   notice and no results.

If a step fails, tell the maintainer and see the rollback section of [docs/RELEASING.md](docs/RELEASING.md).
`CQC_EXECUTION=off` turns the output check and the Solution tab runner off without a rollback. After a
rollback to rc5, workspace files saved by rc6 stay on disk and rc5 ignores them (not tested with rc5 code).

Not in this release: the system/user prompt split ("19b", https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/446, parked) and the eclipse-temurin 25 bump
(https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/438). The pymupdf 2.0 warning in the rc5 entry still applies.

- Solution tab and undocked code-runner page (PR 16): the Results "Solution" tab shows the instructor's
  solution with OneCompiler and OnlineGDB links, can run it locally in the sandbox on a chosen case or typed
  input, compares each student's stored output with the expected output, and warns when more than 80% of at
  least three students differ on one case. "Open in new tab" opens the hidden `code_runner` page, which checks
  the run key and the sandbox before reading anything and shows no student name or score. The workspace is
  saved only while the sandbox was ready. The solution (never student work) goes to onecompiler.com only when
  "Run in OneCompiler" is clicked. Merge `22bcfb9`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/451
- Evaluation: a retried call now records its real usage cost in `cost_usd`; the failed attempts' estimates
  are kept as a budget-only `retry_charge_usd`, so the A/B cost ratio is no longer inflated by retries. The
  A/B report adds an "estimated-cost rows" line and flags `ESTIMATE-DRIVEN` when estimates are 10% or more of
  a side's cost. Eval tooling only; grading is unchanged. Merge `23f2688`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/453
- Evaluation: the eval runner retries a call that ended truncated (`finish_reason=length`) once and records the
  first attempt in `error_detail`. The optional `CQC_EVAL_MAX_TOKENS` (1 to 65536) replaces the eval's own
  32768 output-token limit; unset, requests are unchanged. Eval tooling only; grading is unchanged. Merge
  `535ab91`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/455
- Tests: the hung-primary / high-effort-fallback timing test uses a fake clock instead of the real one, so it
  no longer flakes under CI load. Merge `c73d784`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/456
- Docs: maintainer review guide refreshed. Merges `503553b` (https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/452), `bfc4b79` (https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/454) and https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/457.

## 0.2.0-rc5 - 2026-10-24

Prerelease, on top of 0.2.0-rc4. Grading can now run each student's program in a local Docker sandbox and
compare its output with the instructor's solution (the "output check"). It is opt-in and off by default,
and it is inert on Streamlit Community Cloud. This release also moves dependencies, including pymupdf 2.0,
which has no macOS x86_64 wheel (see the warning below).

What to check (about 10 minutes, synthetic submissions from `evals/datasets` only, never real student work):

1. Do not turn the output check on. Grade one synthetic case. Expected: grading and the score equal what rc4
   gave for the same input (the switch is off by default and no execution plan reaches grading).
2. Only if Docker is installed and running: in Setup, add a synthetic solution, then turn on "Check each
   program's output against the solution". Expected: "Output check is ready: Docker is running and the
   sandbox image is built." (if the image is missing you see "Output check is not ready: exec-runner image is
   not built." and a Build image button). Add inputs 5, 100, 0, press "Run solution on these inputs"; grade a
   correct and a wrong student. Expected: the Output column reads "Match" and "Differs" and the drawer has an
   Output tab. Full steps: "Ten-minute operator check" in [docs/execution-gate.md](docs/execution-gate.md).
3. On Streamlit Community Cloud, or locally with `CQC_EXECUTION=off` in `.env` and a restart. Expected: under
   "Output check (optional)" only the notice "Output check runs programs in a local Docker sandbox and is not
   available here. Grading uses the AI review and the compile check. Run the app from your own computer to
   use it."; no switch and no Build image button; grading is as in step 1.
4. Upload a synthetic PDF as a submission. Expected: its text is extracted as before (pypdf 6.21.2, pymupdf 2.0).
5. Intel Mac (macOS x86_64) only: `poetry install` now fails because pymupdf 2.0 has no wheel for that
   platform and its source build fails (#445, #441). Use an Apple Silicon Mac, Linux or Docker; or, on that
   machine only, set `pymupdf = ">=1,<2"` in `pyproject.toml` and run `poetry lock` locally and do not commit it.
   The maintainer decides whether to revert d8d2bce (#441). Linux and Cloud installs are not affected.

If a step fails, tell the maintainer and see the rollback section of [docs/RELEASING.md](docs/RELEASING.md).
`CQC_EXECUTION=off` turns the output check off without a rollback.

WARNING: pymupdf 2.0 (#441) has no macOS x86_64 wheel, so `poetry install` fails on an Intel Mac. Linux and
Streamlit Community Cloud installs are unaffected (43 PDF tests passed on Linux, per #445).

No app behaviour change from #448, #445 and #443 (eval tooling, CI and docs only). With the output check off,
scores match rc4.

Not in this release: the system/user prompt split ("19b", #446, pending the prompt A/B),
the Solution tab (PR 16), and the eclipse-temurin 25 bump (#438).

- Execution gate in grading (PR 14): `grade_with_rubric(..., execution_plan=None)` can run the student's
  program in the sandbox on the instructor's test cases, compare output and judge the model's sequence,
  output-value and output-format errors against it. Needs Docker locally (image
  `cpcc_task_automation/exec-runner:1`); `CQC_EXECUTION=off` disables it. Nothing supplied a plan until
  #444, and without a plan the prompt and score are unchanged. Merge `55372a4`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/434
- Output-check UI and wiring (PR 15): Setup "Output check (optional)" with the switch "Check each program's
  output against the solution" (off by default), a test-case table, "Run solution on these inputs", an
  optional "Suggest test cases" (the only model call, only on press), an Output column and drawer tab, a
  banner and re-grade for students with no output check, and Remove for gate-added errors. On Streamlit
  Community Cloud or with `CQC_EXECUTION=off` it shows only a notice. Merge `3e9e85e`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/444
- Evaluation: the eval runner retries transport errors (connection reset, timeout, 408, 5xx) up to
  `CQC_EVAL_TRANSPORT_RETRIES` total attempts (default 3, cap 5; 1 turns it off) and records an
  `error_detail` list in the records. CI and eval tooling only; grading is unchanged. Merge `5d7cb8a`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/448
- Dependency: pypdf 6.21.1 to 6.21.2, which fixes three High-rated denial-of-service advisories in PDF
  parsing (long runtimes on malformed cross-reference data, GHSA-6c7f-9265-g8fw, GHSA-jr96-gvgh-j3r4,
  GHSA-gmh7-3g9r-mjh5). `poetry.lock` only. Merge `8360e54`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/449
- Dependencies, python-security group: pypdf 6.20.1 to 6.21.1, certifi 2026.7.22 to 2026.10.19, nbconvert
  7.17.1 to 7.17.2. Merge `7485f12`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/411
- Dependencies, python-minor-patch group: langchain-core 1.6.12, openai 3.35.1, openrouter 1.3.70, pypdf
  6.21.1, posthog 7.73.2, setuptools 84.2.1, pytest-mock 3.17.0. Merge `f3a4617`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/440
- Dependency: openrouter 1.3.70 to 1.3.71 (python-minor-patch group). Merge `9588138`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/447
- Dependency: pymupdf 1.28.2 to 2.0. No macOS x86_64 wheel: `poetry install` fails on an Intel Mac (see the
  warning above). Linux and Cloud are fine. Merge `d8d2bce`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/441
- CI: Dependabot ignores semver-major updates for `pymupdf` and `eclipse-temurin` (`.github/dependabot.yml`)
  until they are evaluated; minor and patch updates still flow. Merge `7f4e864`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/445
- Docs: maintainer review guide `docs/REVIEW-2026-10-26.md`. Merge `c491400`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/443

## 0.2.0-rc4 - 2026-10-24

Prerelease, on top of 0.2.0-rc3. Grading can now check each requirement against the instructor's solution,
and the app can note (and, if you turn it on, remove) a double penalty when a requirement error and a model
error describe the same defect, and Setup can recommend a reasoning effort for the run. The rest is
evaluation tooling and CI.

What to check (about 10 minutes, one synthetic submission from `evals/datasets`, never real student work):

1. Grade it with no solution uploaded. Expected: the score equals what rc3 gave for the same input.
2. Upload a solution under Instructions and press "Check all against the solution". Expected: suggestions
   appear for requirements the solution does not do, and none is applied until you click it (or remove the
   requirement from "Requirements to grade").
3. With a requirement list, grade again (default `CQC_REQUIREMENT_OVERLAP=notes`). Expected: the "Scoring
   notes" section may show "Possible overlap (not applied; both are counted now)" lines, and the score is
   unchanged from step 1's mode.
4. Set `CQC_REQUIREMENT_OVERLAP=drop` in `.env`, restart, re-grade. Expected: a dropped error appears in
   "Scoring notes" with a Reinstate button, and Reinstate restores the notes-mode score.
5. In Setup press "Recommend effort". Expected: a "Recommended effort" block with reasons appears; "Apply <level> effort"
   sets the Reasoning effort setting; "Skip" leaves the registry default; merely viewing a recommendation does
   not change the score of a graded submission.

If a step fails, tell the maintainer and see the rollback section of [docs/RELEASING.md](docs/RELEASING.md).

No app behaviour change from #426, #433, #435, #436, #439 (CI and eval tooling only). Scores match rc3
unless `CQC_REQUIREMENT_OVERLAP=drop` is set.

Not in this release: the execution gate (#434).

- Requirements checked against the solution (`requirement_solution_check.py`, new prompt
  `requirement-solution-check`): one model call per assignment; only a "no" can make a requirement not
  graded, "unclear" stays graded; the solution uploader moves under Instructions. Merge `f1f674f`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/432
- Overlap, one penalty per issue (`requirement_overlap.py`, no model call, no prompt change): a matched
  pair drops the lesser error (a tie keeps the requirement error); `MISSING_REQUIREMENT_*`, compiler and
  execution errors and "Does Not Compile" are never dropped. Default `CQC_REQUIREMENT_OVERLAP=notes`
  (notes only); `drop` and `off` are the other values. Merge `e972830`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/437
- Effort recommendation judge (`effort_recommendation.py`, new prompt `effort-recommendation`; built on #425,
  which is in rc2): one cached model call per assignment shows "Recommended effort" with an Apply button next to the
  Reasoning effort setting. Display and Apply only until a calibrated policy entry exists, so nothing is
  pre-applied; on low confidence or a failed call it recommends the registry default. Merge `951b66c`.
  https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/428
- Evaluation: the `grading-solution` suite runs 4 repeats per case (was the default 2) in
  `model_policy.json`. Merge `ab55080`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/435
- Evaluation: adaptive concurrency for the prompt A/B (starts at up to 64 calls per side, halves on a
  throttle; `CQC_AB_MAX_CONCURRENCY` ceiling default 64, hard cap 256; `CQC_AB_JUDGE_CONCURRENCY` default
  16; budget reserved per call). Eval harness only; grading is unchanged. Merge `9a21664`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/436
- Evaluation: the request capture pins the fence keys of `test-case-generation` and
  `requirement-solution-check`, so the identical-request fast path can skip them. Harness only; production
  keys stay random. Merge `2b102da`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/439
- CI: workflow and Dependabot edits for the exec-runner sandbox image: a `docker` Dependabot entry, an
  intended skip of auto-merge for base-image bumps (PR #426 lists this as "Known unverified"), and a build
  step so the Docker integration tests run in CI. If the skip works, a docker base-image bump will not
  auto-merge. Merge `ae298b8`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/426
- Evaluation: per-suite request-identical fast path, and identical suites are skipped in a mixed A/B.
  Merge `6321194`. https://github.com/christopherqueenconsulting/cpcc_task_automation/pull/433

## 0.2.0-rc3 - 2026-10-23

Prerelease, on top of 0.2.0-rc2. Grading now runs in the background with a live table and a Cancel button,
and on Streamlit Community Cloud the results are no longer saved on the server. Check both with the rc
checklist in [docs/RELEASING.md](docs/RELEASING.md).

What to check, in plain terms:

- Press Grade on a small batch. A live table shows each student's status, which model is answering, and
  how long it has waited. Cancel grading keeps the students who already finished. A request that was
  already sent may still be charged.
- If a student fails, Retry the failed ones, or use another model for just those students; they are merged
  into the same run.
- While a grading run is working, Grade, Clear results, Re-grade, Compare and Keep are paused for every
  session on the same server. Restart the app to clear a stuck run.
- On the Mac, finished students are saved as they finish, so a closed tab does not lose them. On Streamlit
  Community Cloud nothing is saved on the server: keep the page open and download the results. To get the old
  behaviour back on Cloud set `CQC_RESULTS_PERSIST=on` in the app's secrets. Set `CQC_RESULTS_PERSIST=off` on any
  shared host that is not Streamlit Community Cloud.
- If anything looks wrong, set `CQC_GRADING_JOB=off` in `.env` and restart: grading goes back to the old
  one-student-at-a-time path.
- The test-case code below is not connected to grading, so there is nothing to check for it.

- Background grading job: `grading_job.py` with ten states, a live view, Cancel selected and Cancel grading,
  Retry failed, "Use another model" for the failed students (with the effort box), saves after each student,
  a link token in the page address (whoever has that link can watch or cancel the run, so do not share it), at most four live runs, and one shared
  limit on model calls. Results are session-only on Streamlit Community Cloud (a missing `/mount/src`
  means a local machine; `CQC_RESULTS_PERSIST=on|off` overrides). `CQC_GRADING_JOB=off` keeps the old
  path. #430
- Test-case derivation for the future output check (`test_case_generation.py`, `execution_check.py`, the
  `test-case-generation` prompt and its eval suite): reads sample runs from the instructions, suggests up
  to six stdin cases with one model call, and runs them on the reference solution in the Docker sandbox.
  Nothing in grading calls it yet and `CQC_EXECUTION=off` keeps it inert. #429

## 0.2.0-rc2 - 2026-10-23

Prerelease, on top of 0.2.0-rc1. The reasoning effort can now differ per run, which changes the student
time limit and the model label on saved results; the compile check runs in a Docker sandbox when one is
available. Check both with the rc checklist in [docs/RELEASING.md](docs/RELEASING.md).

What to check, in plain terms:

- A new reasoning-effort box sits next to the model on the Grade Assignment page. Leave it on its default
  and grading is exactly as in rc1, and results saved in rc1 still match.
- Docker is optional. Without it, and on Streamlit Community Cloud where there is no Docker, the compile
  check uses the compiler on the host as before and nothing changes for you.
- Nothing in this release runs a student's program. The sandbox is only used to compile, for now.

- Reasoning effort per grading run: a selectbox next to the model (options come from the model's profile),
  a banner when the students in one run were graded at different efforts, "Re-grade this student at another
  effort" with a cost estimate, a neutral side-by-side result and a Keep button that replaces the stored
  result, and a pin per role on the Settings page. With the default choice the grading run key is
  unchanged, so saved results from rc1 still match. The built-in model timeouts now scale with effort
  (low x1, medium x1.25, high x1.5) and the per-student time limit is the sum over the primary and fallback
  model: 1180 s at the registry's current high effort, 820 s at low (it was 800 s). #425
- Docker sandbox for student programs (`docker/exec-runner`, `cqc_cpcc.utilities.program_runner`): no
  network, read-only root, memory, process and output limits, results read through hard caps. Nothing in
  grading runs a student program yet. The compile check uses the sandbox when Docker and the image are
  available and falls back to the host `g++` or `javac` (with the include guard) when they are not. A
  sandbox failure is "cannot verify", never "does not compile". To use it, build the image once
  (optional; rebuild it if you built one before 2026-10-23):
  `docker build -t cpcc_task_automation/exec-runner:1 docker/exec-runner`. The Dependabot and CI edits for
  the image are a separate pull request and are not part of this release. #424

## 0.2.0-rc1 - 2026-10-23

Prerelease. Everything here can change a score or a grading decision for the same input, so this build is checked
with the rc checklist in [docs/RELEASING.md](docs/RELEASING.md) before `0.2.0`. Grading results saved before it
re-grade when you run them again: the prompt versions below are part of the grading run key.

- Reference solution is authoritative in the rubric prompt (`rubric-grading` version 2): what it does that a
  user can see is required, how it does it is not; prompt and output wording match literally; format
  differences follow the course error definitions; nothing that matches it is penalised; feedback never shows
  its code. A "Like the solution" similarity flag shows for the instructor and never changes a score. #414
- The same rules and a fenced, untrusted-data student submission in the exam (errors-only) prompt
  (`exam-grading` version 2), and the model is asked to write the error type exactly as offered. #415
- Disjoint point bands in every rubric: the C++ exam rubric's Unsatisfactory band starts at 1 (rubric version 3.3)
  and the five-point presentation criterion of the CSC113 weeks 4 to 8 and final rubrics no longer overlaps
  (rubric version 1.1). A test pins each rubric's bands to its version. #416
- The student's code block starts on its own line in the submission text sent to the model
  (`### Submission Content:` then the fenced block). #417
- PII guard also fails student e-mail addresses at `cpcc.edu` and `*.cpcc.edu`; a real student reflection was
  removed from an integration test. #420
- The prompt A/B for pull requests runs the head and the base at the same time with 12 calls in flight, and
  keeps a stuck base run from outliving the job. Maintainer tooling only; no effect on grading. #421
- Code version stamped on grading output: result card and JSON export, saved run meta, Settings
  page. Not part of the grading run key. #419
- `docs/RELEASING.md` and the `release.yml` tag workflow (tags `vX.Y.Z` and `vX.Y.Z-rcN` create
  GitHub releases). #419

## 0.1.2 and earlier

`pyproject.toml` has said `0.1.2` since 2024-04-19 (commit 7d175b3) and was never bumped. No
tags or GitHub releases exist before this changelog. The history on `master` starts
2024-02-21. Recent merged pull requests, newest first:

- Eval suite for rubric grading with a reference solution: #413.
- Grading diagnostics and scoring: harshness report #399, each error type counted once #400,
  reconciliation notes and Reinstate #410, LLM Prompt tab #412, bounded LLM calls #398.
- Compile gate keeps host files out of diagnostics and feedback: #395.
- Prompt and model evaluation CI: judge calibration #367 and #368, A/B gate fixes #401 and
  #405, skip the paid A/B when requests are identical #407.
- Give Feedback v2: #392.
- Grade Assignment: separate BrightSpace fetches for instructions and submissions #381.
