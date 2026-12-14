"""Summarize a pseudonymous MFA inventory offline. No identity provider access."""

import argparse
import csv
import io
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

HEADER = ["ref", "role", "enabled", "enrolled", "enforced", "exception_until"]
EVIDENCE = {"yes", "no", "unknown"}
MAX_BYTES = 1_048_576
MAX_ROWS = 10_000


class Invalid(Exception):
    """Messages must never interpolate input values or filenames."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid("Expected an inventory, optional --as-of YYYY-MM-DD and --json.")


def parse_date(text: str) -> date:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    raise Invalid("Use a valid date in YYYY-MM-DD format.")


def classify(enrolled: str, enforced: str, until: date | None, as_of: date) -> str:
    if enrolled == enforced == "yes":
        return "covered"
    if "unknown" in (enrolled, enforced):
        return "unknown"
    if until is None:
        return "gap"
    return "exception" if until >= as_of else "expired"


def review(data: bytes, as_of: date) -> dict:
    if len(data) > MAX_BYTES:
        raise Invalid("Inventory exceeds 1 MiB.")
    stream = io.StringIO(data.decode("utf-8-sig"), newline="")
    rows = csv.reader(stream, strict=True)
    if next(rows, None) != HEADER:
        raise Invalid("Header does not match the six required columns.")
    seen: set[str] = set()
    totals = dict.fromkeys(("covered", "gap", "expired", "exception", "unknown"), 0)
    admin_uncovered = disabled = 0
    actions: Counter[str] = Counter()
    locations: dict[str, list[int]] = {key: [] for key in totals if key != "covered"}
    for index, record in enumerate(rows, 2):
        if index > MAX_ROWS + 1:
            raise Invalid("Inventory exceeds 10,000 records.")
        if len(record) != len(HEADER):
            raise Invalid(f"Record {index} needs exactly six fields.")
        ref, role, enabled, enrolled, enforced, expiry = record
        if not re.fullmatch(r"A-[0-9]{4}", ref) or ref in seen:
            raise Invalid(f"Invalid or duplicate alias at record {index}.")
        seen.add(ref)
        if role not in {"admin", "member"} or enabled not in {"yes", "no"}:
            raise Invalid(f"Invalid role or enabled flag at record {index}.")
        if enrolled not in EVIDENCE or enforced not in EVIDENCE:
            raise Invalid(f"Invalid evidence at record {index}.")
        until = parse_date(expiry) if expiry else None
        if enabled == "no":
            disabled += 1
            continue
        state = classify(enrolled, enforced, until, as_of)
        totals[state] += 1
        if state == "covered":
            continue
        locations[state].append(index)
        admin_uncovered += int(role == "admin")
        if state == "unknown":
            actions["verify_evidence"] += 1
        elif state == "exception":
            actions["review_exception"] += 1
        elif enrolled == "no":
            actions["check_enrollment"] += 1
        else:
            actions["check_enforcement"] += 1

    if not seen:
        raise Invalid("No records found.")
    active = sum(totals.values())
    covered = totals["covered"]
    return {
        "as_of": as_of.isoformat(),
        "enabled": active,
        "disabled": disabled,
        "covered": covered,
        "coverage_percent": round(100 * covered / active, 2) if active else None,
        "admin_uncovered": admin_uncovered,
        "counts": totals,
        "next_actions": dict(sorted(actions.items())),
        "record_numbers": locations,
    }


def main(argv: list[str] | None = None) -> int:
    parser = Parser(prog="review.py", description=__doc__, allow_abbrev=False)
    parser.add_argument("inventory", type=Path)
    parser.add_argument(
        "--as-of", help="Review date (YYYY-MM-DD), defaults to UTC today"
    )
    parser.add_argument("--json", action="store_true", help="Emit a JSON report")
    try:
        args = parser.parse_args(argv)
        today = (
            parse_date(args.as_of)
            if args.as_of is not None
            else datetime.now(timezone.utc).date()
        )
        if not args.inventory.is_file():
            raise Invalid("Expected a readable local file.")
        with args.inventory.open("rb") as source:
            result = review(source.read(MAX_BYTES + 1), today)
    except Invalid as exc:
        print(f"Invalid input. {exc}", file=sys.stderr)
        return 2
    except (OSError, UnicodeError, csv.Error, ValueError):
        print("Could not read a valid UTF-8 CSV inventory.", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        percent = result["coverage_percent"]
        label = f"{percent:.2f}%" if percent is not None else "no enabled accounts"
        print(f"MFA review on {today} UTC")
        print(f"Covered {result['covered']}/{result['enabled']} ({label})")
        print(f"Disabled and excluded {result['disabled']}")
        print(f"Admins without confirmed coverage {result['admin_uncovered']}")
        for state, numbers in result["record_numbers"].items():
            if numbers:
                print(
                    f"{state.title()} ({len(numbers)}) at CSV records "
                    + ", ".join(map(str, numbers))
                )
        for action, count in result["next_actions"].items():
            print(f"{action.replace('_', ' ').capitalize()} ({count})")
    return int(not result["enabled"] or result["covered"] != result["enabled"])


if __name__ == "__main__":
    sys.exit(main())
