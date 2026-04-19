#!/usr/bin/env python3

from __future__ import annotations

import fcntl
import sys
from pathlib import Path

from reminder_service import (
    advance_or_finalize_after_delivery,
    already_delivered_successfully,
    build_daily_digest,
    get_due_reminders,
    iso_utc,
    mark_daily_digest_sent,
    mark_delivery_failed,
    mark_reminder_fired,
    next_attempt_no,
    record_delivery_attempt,
    should_send_daily_digest,
    utc_now,
)

LOCK_PATH = Path("/tmp/reminder_poller.lock")
DELIVERY_TARGET = "discord:reminders-channel"
DEFAULT_TIMEZONE = "America/New_York"


class PollerLock:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._fh = None

    def __enter__(self) -> "PollerLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "w")
        try:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Poller is already running")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._fh is not None:
            try:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            finally:
                self._fh.close()


def send_due_reminder(reminder: dict) -> str:
    """
    Stub for actual Discord/OpenClaw delivery.
    Return a fake external message ID for now.
    """
    print(
        f"[DUE] {reminder['public_id']} | {reminder['title']} | "
        f"next_occurrence={reminder['next_occurrence_at_utc']}"
    )
    return f"stdout-{reminder['public_id']}-{reminder['next_occurrence_at_utc']}"


def send_daily_digest(message: str) -> str:
    """
    Stub for actual Discord/OpenClaw delivery.
    """
    print("[DIGEST]")
    print(message)
    return "stdout-digest"


def process_due_reminders() -> tuple[int, int, int]:
    """
    Returns:
    - due_found
    - due_sent_success
    - due_failed
    """
    now_utc = iso_utc(utc_now())
    due_reminders = get_due_reminders(now_utc)

    due_found = len(due_reminders)
    due_sent_success = 0
    due_failed = 0

    for reminder in due_reminders:
        occurrence_at = reminder["next_occurrence_at_utc"]

        if already_delivered_successfully(reminder["id"], occurrence_at):
            continue

        attempt_no = next_attempt_no(reminder["id"], occurrence_at)

        try:
            external_message_id = send_due_reminder(reminder)
            record_delivery_attempt(
                reminder_id=reminder["id"],
                occurrence_at_utc=occurrence_at,
                delivery_target=DELIVERY_TARGET,
                attempt_no=attempt_no,
                status="success",
                external_message_id=external_message_id,
            )
            fired_at_utc = iso_utc(utc_now())
            mark_reminder_fired(reminder["id"], fired_at_utc)
            advance_or_finalize_after_delivery(reminder, fired_at_utc)
            due_sent_success += 1
        except Exception as exc:
            record_delivery_attempt(
                reminder_id=reminder["id"],
                occurrence_at_utc=occurrence_at,
                delivery_target=DELIVERY_TARGET,
                attempt_no=attempt_no,
                status="failure",
                error_text=str(exc),
            )
            mark_delivery_failed(reminder["id"], iso_utc(utc_now()))
            due_failed += 1

    return due_found, due_sent_success, due_failed


def process_daily_digest(timezone: str = DEFAULT_TIMEZONE) -> bool:
    if not should_send_daily_digest(timezone=timezone, hour=7, minute=0):
        return False

    digest = build_daily_digest(timezone)
    send_daily_digest(digest)
    mark_daily_digest_sent(timezone)
    return True


def main() -> int:
    try:
        with PollerLock(LOCK_PATH):
            due_found, due_sent, due_failed = process_due_reminders()
            digest_sent = process_daily_digest(DEFAULT_TIMEZONE)
            print(
                f"[INFO] due_found={due_found} "
                f"due_sent={due_sent} "
                f"due_failed={due_failed} "
                f"digest_sent={digest_sent}"
            )
        return 0
    except RuntimeError as exc:
        print(f"[INFO] {exc}", file=sys.stderr)
        return 0
    except Exception as exc:
        print(f"[ERROR] Poller failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

