# Reminders (Python + SQLite)

A lightweight, reliable reminder system built with Python and SQLite.

This project provides:

* a persistent reminder store
* a deterministic poller for firing reminders
* a CLI for managing reminders
* a candidate pipeline for ingesting potential reminders from external sources

It is designed to be simple, predictable, and extensible.

---

## Features

### Core Reminders

* Create one-time and recurring reminders
* Timezone-aware scheduling
* Automatic execution via poller
* Mark complete, snooze, or cancel

### Poller

* Single process that checks for due reminders
* Safe execution with file locking
* Idempotent delivery (no duplicate sends)
* Tracks delivery attempts and failures
* Optional daily digest

### Candidate Reminders

* Store "potential reminders" from external sources (email, WhatsApp, etc.)
* Review, approve, or reject candidates
* Approved candidates become real reminders
* Fully atomic approval flow

### CLI

* Create and manage reminders from terminal
* View grouped reminders (Today, Tomorrow, etc.)
* Manage candidate reminders

---

## Project Structure

```
.
├── init_reminders_db.py     # Initializes SQLite schema
├── reminder_service.py      # Core business logic and DB access
├── reminder_poller.py       # Poller that executes reminders
├── reminder_cli.py          # CLI interface
└── data/
    └── reminders.db         # SQLite database
```

---

## Setup

### 1. Create virtual environment (optional)

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Initialize database

```bash
python init_reminders_db.py
```

This creates:

```
data/reminders.db
```

---

## Usage

## Create a reminder

```bash
python reminder_cli.py create \
  --title "Call John" \
  --due "2026-04-19 09:00"
```

---

## List reminders

```bash
python reminder_cli.py list
```

Output is grouped:

```
Today
- R-XXXX Call John (Sun Apr 19 at 9:00 AM)
```

---

## Run the poller

```bash
python reminder_poller.py
```

Behavior:

* finds due reminders
* sends them (currently prints to stdout)
* records delivery
* completes one-time reminders
* advances recurring reminders

Example output:

```
[DUE] R-XXXX | Call John | next_occurrence=...
[INFO] due_found=1 due_sent=1 due_failed=0 digest_sent=False
```

---

## Daily Digest

The poller can send a daily summary once per day.

Preview manually:

```bash
python reminder_cli.py digest
```

Example:

```
Today
- R-XXXX Call John (Sun Apr 19 at 9:00 AM)
```

---

## Manage reminders

### Complete

```bash
python reminder_cli.py complete R-XXXX
```

### Snooze

```bash
python reminder_cli.py snooze R-XXXX --due "2026-04-20 10:00"
```

### Cancel

```bash
python reminder_cli.py cancel R-XXXX
```

---

## Candidate Reminders

Used for ingesting reminders from external sources.

### Add a candidate

```bash
python reminder_cli.py add-candidate \
  --source-type email \
  --source-ref "gmail:123" \
  --source-title "Email from John" \
  --source-excerpt "Send the report by Tuesday" \
  --suggested-title "Send report to John" \
  --due "2026-04-21 10:00"
```

---

### List candidates

```bash
python reminder_cli.py candidates
```

---

### Approve candidate

```bash
python reminder_cli.py approve-candidate C-XXXX
```

Optional override:

```bash
python reminder_cli.py approve-candidate C-XXXX --due "2026-04-22 09:30"
```

---

### Reject candidate

```bash
python reminder_cli.py reject-candidate C-XXXX
```

---

## Key Design Principles

### 1. Single Poller

* One process evaluates all reminders
* No per-reminder cron jobs
* Easier to reason about and debug

### 2. SQLite as Source of Truth

* All state stored in a single DB
* No in-memory scheduling assumptions

### 3. Idempotent Execution

* Each reminder occurrence is delivered once
* Delivery attempts are tracked

### 4. Atomic Candidate Approval

* Candidate → Reminder conversion is transactional
* No partial states

### 5. Timezone Correctness

* All times stored in UTC
* Displayed in local timezone

---

## Current Limitations

* Delivery is stubbed (stdout only)
* No UI (CLI only)
* Recurrence support is basic:

  * none
  * daily
  * weekly
  * weekdays
* No retry backoff logic (simple retry on next poll)

---

## Future Enhancements

* Integrate with Discord / Slack / email for delivery
* Add retry strategies and alerting
* Support richer recurrence rules
* Add UI or dashboard
* Add tagging / prioritization
* Add search and filtering

---

## Use Cases

* Personal task reminders
* Lightweight scheduling system
* Backend reminder engine for bots (e.g., Discord agents)
* Aggregating tasks from email, WhatsApp, etc.

---


## License

This project is licensed under the MIT License.

See the LICENSE file for details.


