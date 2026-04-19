#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from typing import Any

from reminder_service import (
    add_candidate_reminder,
    approve_candidate,
    build_daily_digest,
    cancel_reminder,
    complete_reminder,
    create_reminder,
    format_local,
    list_active_reminders,
    list_candidate_reminders,
    list_grouped_reminders,
    reject_candidate,
    snooze_reminder,
)

DEFAULT_TIMEZONE = "America/New_York"


def print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, sort_keys=True))


def cmd_create(args: argparse.Namespace) -> None:
    reminder = create_reminder(
        title=args.title,
        due_at_local=args.due,
        timezone=args.timezone,
        notes=args.notes,
        recurrence_type=args.recurrence,
        actor="cli",
    )
    print(f"Created {reminder['public_id']}")
    print(f"Title: {reminder['title']}")
    print(f"When: {format_local(reminder['next_occurrence_at_utc'], reminder['timezone'])}")
    print(f"Timezone: {reminder['timezone']}")


def cmd_list(args: argparse.Namespace) -> None:
    groups = list_grouped_reminders(timezone=args.timezone, include_overdue=True)

    def render(title: str, items: list[dict[str, Any]]) -> None:
        if not items and title != "Today":
            return
        print(title)
        if not items:
            print("- none")
            print()
            return
        for item in items:
            when = format_local(item["next_occurrence_at_utc"], args.timezone)
            print(f"- {item['public_id']} {item['title']} ({when}) [{item['status']}]")
        print()

    render("Overdue", groups["overdue"])
    render("Today", groups["today"])
    render("Tomorrow", groups["tomorrow"])
    render("Later this week", groups["later_this_week"])
    render("Next week or later", groups["next_week_or_later"])


def cmd_list_active(args: argparse.Namespace) -> None:
    reminders = list_active_reminders()
    print_json(reminders)


def cmd_complete(args: argparse.Namespace) -> None:
    reminder = complete_reminder(args.public_id, actor="cli")
    print(f"Completed {reminder['public_id']}")


def cmd_snooze(args: argparse.Namespace) -> None:
    reminder = snooze_reminder(
        public_id=args.public_id,
        new_due_at_local=args.due,
        timezone=args.timezone,
        actor="cli",
    )
    print(f"Snoozed {reminder['public_id']}")
    print(f"New due: {format_local(reminder['next_occurrence_at_utc'], reminder['timezone'])}")


def cmd_cancel(args: argparse.Namespace) -> None:
    reminder = cancel_reminder(args.public_id, actor="cli")
    print(f"Cancelled {reminder['public_id']}")


def cmd_digest(args: argparse.Namespace) -> None:
    print(build_daily_digest(args.timezone))


def cmd_candidates(args: argparse.Namespace) -> None:
    candidates = list_candidate_reminders(status=args.status)
    if not candidates:
        print("No candidate reminders.")
        return

    for item in candidates:
        print(f"{item['public_id']} [{item['source_type']}]")
        print(f"Suggested: {item['suggested_title']}")
        if item["suggested_due_at_utc"]:
            print(f"Suggested due: {format_local(item['suggested_due_at_utc'], item['timezone'])}")
        if item["source_title"]:
            print(f"Source: {item['source_title']}")
        if item["source_excerpt"]:
            print(f"Excerpt: {item['source_excerpt']}")
        print(f"Status: {item['status']}")
        print()


def cmd_approve_candidate(args: argparse.Namespace) -> None:
    reminder = approve_candidate(
        candidate_public_id=args.candidate_id,
        actor="cli",
        override_due_at_local=args.due,
        override_timezone=args.timezone,
    )
    print(f"Approved into reminder {reminder['public_id']}")
    print(f"Title: {reminder['title']}")
    print(f"When: {format_local(reminder['next_occurrence_at_utc'], reminder['timezone'])}")


def cmd_reject_candidate(args: argparse.Namespace) -> None:
    candidate = reject_candidate(candidate_public_id=args.candidate_id, actor="cli")
    print(f"Rejected {candidate['public_id']}")


def cmd_add_candidate(args: argparse.Namespace) -> None:
    candidate = add_candidate_reminder(
        source_type=args.source_type,
        source_ref=args.source_ref,
        source_title=args.source_title,
        source_excerpt=args.source_excerpt,
        suggested_title=args.suggested_title,
        timezone=args.timezone,
        suggested_due_at_local=args.due,
        suggested_notes=args.notes,
        confidence=args.confidence,
        actor="cli",
    )
    print(f"Created candidate {candidate['public_id']}")
    print(f"Suggested: {candidate['suggested_title']}")
    if candidate["suggested_due_at_utc"]:
        print(f"Suggested due: {format_local(candidate['suggested_due_at_utc'], candidate['timezone'])}")
    print(f"Source type: {candidate['source_type']}")
    print(f"Source ref: {candidate['source_ref']}")

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Reminder CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_create = sub.add_parser("create", help="Create a reminder")
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--due", required=True, help='Local datetime like "2026-04-19 09:00"')
    p_create.add_argument("--timezone", default=DEFAULT_TIMEZONE)
    p_create.add_argument("--notes")
    p_create.add_argument("--recurrence", default="none", choices=["none", "daily", "weekly", "weekdays"])
    p_create.set_defaults(func=cmd_create)

    p_list = sub.add_parser("list", help="List grouped reminders")
    p_list.add_argument("--timezone", default=DEFAULT_TIMEZONE)
    p_list.set_defaults(func=cmd_list)

    p_list_active = sub.add_parser("list-active", help="List raw active reminders as JSON")
    p_list_active.set_defaults(func=cmd_list_active)

    p_complete = sub.add_parser("complete", help="Complete a reminder")
    p_complete.add_argument("public_id")
    p_complete.set_defaults(func=cmd_complete)

    p_snooze = sub.add_parser("snooze", help="Snooze a reminder")
    p_snooze.add_argument("public_id")
    p_snooze.add_argument("--due", required=True, help='Local datetime like "2026-04-20 10:00"')
    p_snooze.add_argument("--timezone", default=DEFAULT_TIMEZONE)
    p_snooze.set_defaults(func=cmd_snooze)

    p_cancel = sub.add_parser("cancel", help="Cancel a reminder")
    p_cancel.add_argument("public_id")
    p_cancel.set_defaults(func=cmd_cancel)

    p_digest = sub.add_parser("digest", help="Show digest preview")
    p_digest.add_argument("--timezone", default=DEFAULT_TIMEZONE)
    p_digest.set_defaults(func=cmd_digest)

    p_candidates = sub.add_parser("candidates", help="List candidate reminders")
    p_candidates.add_argument("--status", default="new", choices=["new", "approved", "rejected", "ignored"])
    p_candidates.set_defaults(func=cmd_candidates)

    p_add_candidate = sub.add_parser("add-candidate", help="Add a candidate reminder")
    p_add_candidate.add_argument("--source-type", required=True, choices=["email", "whatsapp"])
    p_add_candidate.add_argument("--source-ref", required=True)
    p_add_candidate.add_argument("--source-title")
    p_add_candidate.add_argument("--source-excerpt")
    p_add_candidate.add_argument("--suggested-title", required=True)
    p_add_candidate.add_argument("--due", help='Optional local datetime like "2026-04-20 10:00"')
    p_add_candidate.add_argument("--timezone", default=DEFAULT_TIMEZONE)
    p_add_candidate.add_argument("--notes")
    p_add_candidate.add_argument("--confidence", type=float)
    p_add_candidate.set_defaults(func=cmd_add_candidate)

    p_approve = sub.add_parser("approve-candidate", help="Approve a candidate reminder")
    p_approve.add_argument("candidate_id")
    p_approve.add_argument("--due", help='Optional override local datetime like "2026-04-20 10:00"')
    p_approve.add_argument("--timezone", default=None)
    p_approve.set_defaults(func=cmd_approve_candidate)

    p_reject = sub.add_parser("reject-candidate", help="Reject a candidate reminder")
    p_reject.add_argument("candidate_id")
    p_reject.set_defaults(func=cmd_reject_candidate)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

