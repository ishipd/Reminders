#!/usr/bin/env python3

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

DB_PATH = Path.home() / "Experiments" / "Reminders" / "data" / "reminders.db"


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_utc(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def localize_naive(local_dt_str: str, timezone_name: str) -> datetime:
    """
    Expects:
    2026-04-19 09:00
    or
    2026-04-19T09:00
    """
    normalized = local_dt_str.replace("T", " ")
    dt = datetime.strptime(normalized, "%Y-%m-%d %H:%M")
    return dt.replace(tzinfo=ZoneInfo(timezone_name))


def to_utc_iso_from_local(local_dt_str: str, timezone_name: str) -> str:
    return iso_utc(localize_naive(local_dt_str, timezone_name))


def format_local(utc_iso: str, timezone_name: str) -> str:
    dt = parse_utc(utc_iso).astimezone(ZoneInfo(timezone_name))
    return dt.strftime("%A, %B %d, %Y at %I:%M %p").replace(" 0", " ")


def format_local_short(utc_iso: str, timezone_name: str) -> str:
    dt = parse_utc(utc_iso).astimezone(ZoneInfo(timezone_name))
    return dt.strftime("%a %b %d at %I:%M %p").replace(" 0", " ")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _generate_public_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def _log_action(
    conn: sqlite3.Connection,
    action_type: str,
    actor: str,
    reminder_id: int | None = None,
    candidate_id: int | None = None,
    action_json: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO reminder_actions (
            reminder_id, candidate_id, action_type, action_json, actor, created_at_utc
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            reminder_id,
            candidate_id,
            action_type,
            json.dumps(action_json) if action_json is not None else None,
            actor,
            iso_utc(utc_now()),
        ),
    )


def _create_reminder_in_conn(
    conn: sqlite3.Connection,
    title: str,
    due_at_local: str,
    timezone: str,
    notes: str | None = None,
    source_type: str = "manual",
    source_ref: str | None = None,
    recurrence_type: str = "none",
    recurrence_json: dict[str, Any] | None = None,
    actor: str = "system",
) -> dict[str, Any]:
    now = iso_utc(utc_now())
    due_at_utc = to_utc_iso_from_local(due_at_local, timezone)
    public_id = _generate_public_id("R")

    cur = conn.execute(
        """
        INSERT INTO reminders (
            public_id, title, notes, status, source_type, source_ref,
            due_at_utc, timezone, recurrence_type, recurrence_json,
            snoozed_until_utc, last_fired_at_utc, next_occurrence_at_utc,
            created_at_utc, updated_at_utc, completed_at_utc
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            public_id,
            title,
            notes,
            "scheduled",
            source_type,
            source_ref,
            due_at_utc,
            timezone,
            recurrence_type,
            json.dumps(recurrence_json) if recurrence_json else None,
            None,
            None,
            due_at_utc,
            now,
            now,
            None,
        ),
    )
    reminder_id = int(cur.lastrowid)

    _log_action(
        conn,
        action_type="create_reminder",
        actor=actor,
        reminder_id=reminder_id,
        action_json={
            "title": title,
            "due_at_local": due_at_local,
            "timezone": timezone,
            "recurrence_type": recurrence_type,
        },
    )

    row = conn.execute(
        "SELECT * FROM reminders WHERE id = ?",
        (reminder_id,),
    ).fetchone()

    return dict(row)


def create_reminder(
    title: str,
    due_at_local: str,
    timezone: str,
    notes: str | None = None,
    source_type: str = "manual",
    source_ref: str | None = None,
    recurrence_type: str = "none",
    recurrence_json: dict[str, Any] | None = None,
    actor: str = "system",
) -> dict[str, Any]:
    with get_conn() as conn:
        return _create_reminder_in_conn(
            conn=conn,
            title=title,
            due_at_local=due_at_local,
            timezone=timezone,
            notes=notes,
            source_type=source_type,
            source_ref=source_ref,
            recurrence_type=recurrence_type,
            recurrence_json=recurrence_json,
            actor=actor,
        )


def get_reminder_by_public_id(public_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM reminders WHERE public_id = ?",
            (public_id,),
        ).fetchone()
        return dict(row) if row else None


def list_active_reminders() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM reminders
            WHERE status IN ('scheduled', 'snoozed', 'failed')
            ORDER BY next_occurrence_at_utc ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def _local_date_bucket(local_due: datetime, today_local: date) -> str:
    due_date = local_due.date()
    tomorrow = today_local + timedelta(days=1)

    if due_date < today_local:
        return "overdue"
    if due_date == today_local:
        return "today"
    if due_date == tomorrow:
        return "tomorrow"

    end_of_week = today_local + timedelta(days=(6 - today_local.weekday()))
    if due_date <= end_of_week:
        return "later_this_week"

    return "next_week_or_later"


def list_grouped_reminders(
    timezone: str,
    include_overdue: bool = True,
) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {
        "overdue": [],
        "today": [],
        "tomorrow": [],
        "later_this_week": [],
        "next_week_or_later": [],
    }

    now_local = utc_now().astimezone(ZoneInfo(timezone))
    today_local = now_local.date()

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM reminders
            WHERE status IN ('scheduled', 'snoozed', 'failed')
            ORDER BY next_occurrence_at_utc ASC
            """
        ).fetchall()

    for row in rows:
        item = dict(row)
        local_due = parse_utc(item["next_occurrence_at_utc"]).astimezone(ZoneInfo(timezone))
        bucket = _local_date_bucket(local_due, today_local)

        if bucket == "overdue" and not include_overdue:
            continue

        groups[bucket].append(item)

    return groups


def complete_reminder(public_id: str, actor: str) -> dict[str, Any]:
    now = iso_utc(utc_now())

    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM reminders WHERE public_id = ?",
            (public_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Reminder not found: {public_id}")

        if row["status"] in ("completed", "cancelled"):
            return dict(row)

        conn.execute(
            """
            UPDATE reminders
            SET status = ?, completed_at_utc = ?, updated_at_utc = ?
            WHERE public_id = ?
            """,
            ("completed", now, now, public_id),
        )

        _log_action(
            conn,
            action_type="complete_reminder",
            actor=actor,
            reminder_id=row["id"],
            action_json={"public_id": public_id},
        )

        updated = conn.execute(
            "SELECT * FROM reminders WHERE public_id = ?",
            (public_id,),
        ).fetchone()

    return dict(updated)


def snooze_reminder(public_id: str, new_due_at_local: str, timezone: str, actor: str) -> dict[str, Any]:
    now = iso_utc(utc_now())
    new_due_at_utc = to_utc_iso_from_local(new_due_at_local, timezone)

    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM reminders WHERE public_id = ?",
            (public_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Reminder not found: {public_id}")

        if row["status"] in ("completed", "cancelled"):
            raise ValueError(f"Cannot snooze reminder in status {row['status']}")

        conn.execute(
            """
            UPDATE reminders
            SET status = ?, snoozed_until_utc = ?, next_occurrence_at_utc = ?, updated_at_utc = ?
            WHERE public_id = ?
            """,
            ("snoozed", new_due_at_utc, new_due_at_utc, now, public_id),
        )

        _log_action(
            conn,
            action_type="snooze_reminder",
            actor=actor,
            reminder_id=row["id"],
            action_json={
                "public_id": public_id,
                "new_due_at_local": new_due_at_local,
                "timezone": timezone,
            },
        )

        updated = conn.execute(
            "SELECT * FROM reminders WHERE public_id = ?",
            (public_id,),
        ).fetchone()

    return dict(updated)


def cancel_reminder(public_id: str, actor: str) -> dict[str, Any]:
    now = iso_utc(utc_now())

    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM reminders WHERE public_id = ?",
            (public_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Reminder not found: {public_id}")

        if row["status"] == "cancelled":
            return dict(row)

        conn.execute(
            """
            UPDATE reminders
            SET status = ?, updated_at_utc = ?
            WHERE public_id = ?
            """,
            ("cancelled", now, public_id),
        )

        _log_action(
            conn,
            action_type="cancel_reminder",
            actor=actor,
            reminder_id=row["id"],
            action_json={"public_id": public_id},
        )

        updated = conn.execute(
            "SELECT * FROM reminders WHERE public_id = ?",
            (public_id,),
        ).fetchone()

    return dict(updated)


def get_due_reminders(now_utc_iso: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM reminders
            WHERE status IN ('scheduled', 'snoozed', 'failed')
              AND next_occurrence_at_utc <= ?
            ORDER BY next_occurrence_at_utc ASC
            """,
            (now_utc_iso,),
        ).fetchall()
        return [dict(r) for r in rows]


def already_delivered_successfully(reminder_id: int, occurrence_at_utc: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT 1
            FROM delivery_attempts
            WHERE reminder_id = ?
              AND occurrence_at_utc = ?
              AND status = 'success'
            LIMIT 1
            """,
            (reminder_id, occurrence_at_utc),
        ).fetchone()
        return row is not None


def next_attempt_no(reminder_id: int, occurrence_at_utc: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(MAX(attempt_no), 0) AS max_attempt
            FROM delivery_attempts
            WHERE reminder_id = ?
              AND occurrence_at_utc = ?
            """,
            (reminder_id, occurrence_at_utc),
        ).fetchone()
        return int(row["max_attempt"]) + 1


def record_delivery_attempt(
    reminder_id: int,
    occurrence_at_utc: str,
    delivery_target: str,
    attempt_no: int,
    status: str,
    error_text: str | None = None,
    external_message_id: str | None = None,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO delivery_attempts (
                reminder_id, occurrence_at_utc, delivery_target, attempt_no,
                status, error_text, external_message_id, attempted_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reminder_id,
                occurrence_at_utc,
                delivery_target,
                attempt_no,
                status,
                error_text,
                external_message_id,
                iso_utc(utc_now()),
            ),
        )


def compute_next_occurrence(reminder: dict[str, Any], from_occurrence_utc: str) -> str | None:
    recurrence_type = reminder["recurrence_type"]
    current = parse_utc(from_occurrence_utc)

    if recurrence_type == "none":
        return None

    if recurrence_type == "daily":
        return iso_utc(current + timedelta(days=1))

    if recurrence_type == "weekly":
        return iso_utc(current + timedelta(weeks=1))

    if recurrence_type == "weekdays":
        next_dt = current + timedelta(days=1)
        while next_dt.astimezone(ZoneInfo(reminder["timezone"])).weekday() >= 5:
            next_dt += timedelta(days=1)
        return iso_utc(next_dt)

    if recurrence_type == "custom":
        raise NotImplementedError("custom recurrence is not implemented in v1")

    raise ValueError(f"Unsupported recurrence_type: {recurrence_type}")


def mark_reminder_fired(reminder_id: int, fired_at_utc: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE reminders
            SET last_fired_at_utc = ?, updated_at_utc = ?
            WHERE id = ?
            """,
            (fired_at_utc, fired_at_utc, reminder_id),
        )


def advance_or_finalize_after_delivery(reminder: dict[str, Any], delivered_at_utc: str) -> None:
    next_occ = compute_next_occurrence(reminder, reminder["next_occurrence_at_utc"])

    with get_conn() as conn:
        if next_occ is None:
            conn.execute(
                """
                UPDATE reminders
                SET status = 'completed',
                    completed_at_utc = ?,
                    updated_at_utc = ?
                WHERE id = ?
                """,
                (delivered_at_utc, delivered_at_utc, reminder["id"]),
            )
        else:
            conn.execute(
                """
                UPDATE reminders
                SET status = 'scheduled',
                    snoozed_until_utc = NULL,
                    next_occurrence_at_utc = ?,
                    updated_at_utc = ?
                WHERE id = ?
                """,
                (next_occ, delivered_at_utc, reminder["id"]),
            )


def mark_delivery_failed(reminder_id: int, updated_at_utc: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE reminders
            SET status = 'failed',
                updated_at_utc = ?
            WHERE id = ?
            """,
            (updated_at_utc, reminder_id),
        )


def add_candidate_reminder(
    source_type: str,
    source_ref: str,
    source_title: str | None,
    source_excerpt: str | None,
    suggested_title: str,
    timezone: str,
    suggested_due_at_local: str | None = None,
    suggested_notes: str | None = None,
    confidence: float | None = None,
    actor: str = "system",
) -> dict[str, Any]:
    now = iso_utc(utc_now())
    public_id = _generate_public_id("C")
    suggested_due_at_utc = (
        to_utc_iso_from_local(suggested_due_at_local, timezone)
        if suggested_due_at_local
        else None
    )

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO candidate_reminders (
                public_id, source_type, source_ref, source_title, source_excerpt,
                suggested_title, suggested_notes, suggested_due_at_utc,
                timezone, confidence, status, created_at_utc, updated_at_utc, reviewed_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                public_id,
                source_type,
                source_ref,
                source_title,
                source_excerpt,
                suggested_title,
                suggested_notes,
                suggested_due_at_utc,
                timezone,
                confidence,
                "new",
                now,
                now,
                None,
            ),
        )
        candidate_id = int(cur.lastrowid)

        _log_action(
            conn,
            action_type="add_candidate_reminder",
            actor=actor,
            candidate_id=candidate_id,
            action_json={
                "source_type": source_type,
                "source_ref": source_ref,
                "suggested_title": suggested_title,
            },
        )

        row = conn.execute(
            "SELECT * FROM candidate_reminders WHERE id = ?",
            (candidate_id,),
        ).fetchone()

    return dict(row)


def list_candidate_reminders(status: str = "new") -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM candidate_reminders
            WHERE status = ?
            ORDER BY created_at_utc ASC
            """,
            (status,),
        ).fetchall()
        return [dict(r) for r in rows]


def approve_candidate(
    candidate_public_id: str,
    actor: str,
    override_due_at_local: str | None = None,
    override_timezone: str | None = None,
) -> dict[str, Any]:
    now = iso_utc(utc_now())

    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM candidate_reminders
            WHERE public_id = ?
            """,
            (candidate_public_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Candidate not found: {candidate_public_id}")
        if row["status"] != "new":
            raise ValueError(f"Candidate not in approvable state: {row['status']}")

        timezone = override_timezone or row["timezone"]
        if override_due_at_local:
            due_at_local = override_due_at_local
        elif row["suggested_due_at_utc"]:
            due_dt_local = parse_utc(row["suggested_due_at_utc"]).astimezone(ZoneInfo(timezone))
            due_at_local = due_dt_local.strftime("%Y-%m-%d %H:%M")
        else:
            raise ValueError("Candidate has no suggested due time; provide override_due_at_local")

        reminder = _create_reminder_in_conn(
            conn=conn,
            title=row["suggested_title"],
            due_at_local=due_at_local,
            timezone=timezone,
            notes=row["suggested_notes"],
            source_type="candidate_approved",
            source_ref=f"{row['source_type']}:{row['source_ref']}",
            actor=actor,
        )

        conn.execute(
            """
            UPDATE candidate_reminders
            SET status = 'approved',
                reviewed_at_utc = ?,
                updated_at_utc = ?
            WHERE public_id = ?
            """,
            (now, now, candidate_public_id),
        )

        _log_action(
            conn,
            action_type="approve_candidate",
            actor=actor,
            candidate_id=row["id"],
            action_json={
                "candidate_public_id": candidate_public_id,
                "reminder_public_id": reminder["public_id"],
            },
        )

    return reminder


def reject_candidate(candidate_public_id: str, actor: str) -> dict[str, Any]:
    now = iso_utc(utc_now())

    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM candidate_reminders
            WHERE public_id = ?
            """,
            (candidate_public_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Candidate not found: {candidate_public_id}")

        conn.execute(
            """
            UPDATE candidate_reminders
            SET status = 'rejected',
                reviewed_at_utc = ?,
                updated_at_utc = ?
            WHERE public_id = ?
            """,
            (now, now, candidate_public_id),
        )

        _log_action(
            conn,
            action_type="reject_candidate",
            actor=actor,
            candidate_id=row["id"],
            action_json={"candidate_public_id": candidate_public_id},
        )

        updated = conn.execute(
            "SELECT * FROM candidate_reminders WHERE public_id = ?",
            (candidate_public_id,),
        ).fetchone()

    return dict(updated)


def should_send_daily_digest(timezone: str, hour: int = 7, minute: int = 0) -> bool:
    now_local = utc_now().astimezone(ZoneInfo(timezone))
    target_date = now_local.date().isoformat()
    target_time = time(hour=hour, minute=minute)

    if now_local.time() < target_time:
        return False

    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM system_state WHERE key = 'last_daily_digest_local_date'"
        ).fetchone()
        if row and row["value"] == target_date:
            return False

    return True


def mark_daily_digest_sent(timezone: str) -> None:
    now = iso_utc(utc_now())
    local_date = utc_now().astimezone(ZoneInfo(timezone)).date().isoformat()

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO system_state (key, value, updated_at_utc)
            VALUES ('last_daily_digest_local_date', ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at_utc = excluded.updated_at_utc
            """,
            (local_date, now),
        )


def build_daily_digest(timezone: str) -> str:
    groups = list_grouped_reminders(timezone=timezone, include_overdue=True)

    def render_group(title: str, items: list[dict[str, Any]]) -> list[str]:
        lines = [title]
        for item in items:
            local_time = format_local_short(item["next_occurrence_at_utc"], timezone)
            lines.append(f"- {item['public_id']} {item['title']} ({local_time})")
        return lines

    sections: list[str] = []

    if groups["overdue"]:
        sections.extend(render_group("Overdue", groups["overdue"]))
        sections.append("")

    sections.extend(render_group("Today", groups["today"]))

    if groups["tomorrow"]:
        sections.append("")
        sections.extend(render_group("Tomorrow", groups["tomorrow"]))

    if groups["later_this_week"]:
        sections.append("")
        sections.extend(render_group("Later this week", groups["later_this_week"]))

    if groups["next_week_or_later"]:
        sections.append("")
        sections.extend(render_group("Next week or later", groups["next_week_or_later"]))

    return "\n".join(sections).strip()

