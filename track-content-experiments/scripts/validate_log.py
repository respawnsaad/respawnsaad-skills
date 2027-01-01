#!/usr/bin/env python3
"""Validate a synthetic or local experiment-log CSV; never modify it."""
import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path

COLUMNS = (
    "start_date", "end_date", "hypothesis", "variable_changed", "sample_size",
    "primary_metric_before", "primary_metric_after", "decision", "confounders",
)
COUNTS = ("sample_size", "primary_metric_before", "primary_metric_after")
TEXT = ("hypothesis", "variable_changed", "decision", "confounders")


class ValidationError(ValueError):
    """A schema error, expressed without exposing contents of the CSV."""


def parse_date(value: str, field: str) -> date:
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except ValueError:
        pass
    raise ValidationError(f"{field} must be YYYY-MM-DD")


def validate(path: Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader, None)
            if not header:
                raise ValidationError("empty CSV")
            if len(header) != len(set(header)):
                raise ValidationError("duplicate column")
            for name in COLUMNS:
                if name not in header:
                    raise ValidationError(f"missing column: {name}")
            if set(header) != set(COLUMNS):
                raise ValidationError("unexpected column")

            count = 0
            for row in reader:
                try:
                    if len(row) != len(COLUMNS):
                        raise ValidationError(f"expected {len(COLUMNS)} columns")
                    record = dict(zip(header, row))
                    start = parse_date(record["start_date"], "start_date")
                    end = parse_date(record["end_date"], "end_date")
                    if end < start:
                        raise ValidationError("end_date precedes start_date")
                    for field in COUNTS:
                        if not re.fullmatch(r"[0-9]+", record[field]):
                            raise ValidationError(
                                f"{field} must be a non-negative whole number"
                            )
                    for field in TEXT:
                        if not record[field].strip():
                            raise ValidationError(f"{field} is blank")
                except ValidationError as exc:
                    raise ValidationError(f"line {reader.line_num}: {exc}") from None
                count += 1
            if not count:
                raise ValidationError("no experiment rows")
            return count
        except csv.Error:
            raise ValidationError(f"line {reader.line_num}: malformed CSV") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    args = parser.parse_args()
    try:
        count = validate(args.csv_file)
    except ValidationError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except UnicodeError:
        print("FAIL: not valid UTF-8", file=sys.stderr)
        return 1
    except OSError:
        print("FAIL: cannot read CSV", file=sys.stderr)
        return 1
    print(f"PASS: {count} experiment row{'s' if count != 1 else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
