#!/usr/bin/env python3

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path.home() / "Experiments" / "Reminders" / "data" / "reminders.db"

SCHEMA = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    notes TEXT,
    status TEXT NOT NULL CHECK (status IN (
        'scheduled',
        'snoozed',
        'completed',
        'cancelled',
        'failed'
    )),
    source_type TEXT NOT NULL CHECK (source_type IN (
        'manual',
        'email',
        'whatsapp',
        'candidate_approved'
    )),
    source_ref TEXT,
    due_at_utc TEXT NOT NULL,
    timezone TEXT NOT NULL,
    recurrence_type TEXT NOT NULL DEFAULT 'none' CHECK (recurrence_type IN (
        'none',
        'daily',
        'weekly',
        'weekdays',
        'custom'
    )),
    recurrence_json TEXT,
    snoozed_until_utc TEXT,
    last_fired_at_utc TEXT,
    next_occurrence_at_utc TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL,
    completed_at_utc TEXT
);

CREATE TABLE IF NOT EXISTS candidate_reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL CHECK (source_type IN ('email', 'whatsapp')),
    source_ref TEXT NOT NULL,
    source_title TEXT,
    source_excerpt TEXT,
    suggested_title TEXT NOT NULL,
    suggested_notes TEXT,
    suggested_due_at_utc TEXT,
    timezone TEXT NOT NULL,
    confidence REAL,
    status TEXT NOT NULL CHECK (status IN (
        'new',
        'approved',
        'rejected',
        'ignored'
    )),
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL,
    reviewed_at_utc TEXT
);

CREATE TABLE IF NOT EXISTS delivery_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reminder_id INTEGER NOT NULL,
    occurrence_at_utc TEXT NOT NULL,
    delivery_target TEXT NOT NULL,
    attempt_no INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'failure')),
    error_text TEXT,
    external_message_id TEXT,
    attempted_at_utc TEXT NOT NULL,
    UNIQUE(reminder_id, occurrence_at_utc, attempt_no),
    FOREIGN KEY(reminder_id) REFERENCES reminders(id)
);

CREATE TABLE IF NOT EXISTS reminder_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reminder_id INTEGER,
    candidate_id INTEGER,
    action_type TEXT NOT NULL,
    action_json TEXT,
    actor TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    FOREIGN KEY(reminder_id) REFERENCES reminders(id),
    FOREIGN KEY(candidate_id) REFERENCES candidate_reminders(id)
);

CREATE TABLE IF NOT EXISTS system_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_reminders_status_next_occ
ON reminders(status, next_occurrence_at_utc);

CREATE INDEX IF NOT EXISTS idx_reminders_public_id
ON reminders(public_id);

CREATE INDEX IF NOT EXISTS idx_candidates_status
ON candidate_reminders(status);

CREATE INDEX IF NOT EXISTS idx_delivery_reminder_occ
ON delivery_attempts(reminder_id, occurrence_at_utc);
"""


def main() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(SCHEMA)

    print(f"Initialized reminders DB at: {DB_PATH}")


if __name__ == "__main__":
    main()

