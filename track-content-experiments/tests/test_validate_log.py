"""Offline CLI regression tests using synthetic CSVs only."""
import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "validate_log.py"
FIXTURE = SKILL / "evals" / "fixtures" / "valid-experiment-log.csv"


class ValidatorTests(unittest.TestCase):
    def run_validator(self, path):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(path)],
            capture_output=True, text=True, check=False,
        )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.csv"
        with FIXTURE.open(newline="", encoding="utf-8") as stream:
            self.header, self.row = list(csv.reader(stream))

    def write(self, header, *rows):
        with self.path.open("w", newline="", encoding="utf-8") as stream:
            csv.writer(stream).writerows([header, *rows])

    def assert_failure(self, expected):
        before = self.path.read_bytes()
        result = self.run_validator(self.path)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(expected, result.stderr)
        self.assertEqual(self.path.read_bytes(), before)

    def test_passing_fixture_is_read_only(self):
        before = FIXTURE.read_bytes()
        result = self.run_validator(FIXTURE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "PASS: 1 experiment row")
        self.assertEqual(FIXTURE.read_bytes(), before)

    def test_missing_column(self):
        self.write(self.header[:-1], self.row[:-1])
        self.assert_failure("missing column: confounders")

    def test_duplicate_and_unknown_columns(self):
        self.write(self.header + [self.header[0]], self.row + [self.row[0]])
        self.assert_failure("duplicate column")
        self.write(self.header + ["extra"], self.row + ["text"])
        self.assert_failure("unexpected column")

    def test_invalid_impossible_and_noncanonical_date(self):
        for bad in ("2026-02-30", "01/01/2026", "20260101", "2026-W01-1"):
            with self.subTest(bad=bad):
                self.write(self.header, [bad] + self.row[1:])
                self.assert_failure("start_date must be YYYY-MM-DD")

    def test_reversed_date_range(self):
        self.write(self.header, ["2026-01-08"] + self.row[1:])
        self.assert_failure("end_date precedes start_date")

    def test_empty_and_header_only_files(self):
        self.path.write_text("", encoding="utf-8")
        self.assert_failure("empty CSV")
        self.write(self.header)
        self.assert_failure("no experiment rows")

    def test_missing_or_extra_cells(self):
        self.write(self.header, self.row[:-1])
        self.assert_failure("expected 9 columns")
        self.write(self.header, self.row + ["extra"])
        self.assert_failure("expected 9 columns")

    def test_blank_required_text_and_invalid_counts(self):
        row = self.row.copy()
        row[2] = "  "
        self.write(self.header, row)
        self.assert_failure("hypothesis is blank")
        for index in (4, 5, 6):
            for value in ("-1", "1.5", "NaN", ""):
                row = self.row.copy()
                row[index] = value
                self.write(self.header, row)
                self.assert_failure("non-negative whole number")

    def test_reordered_headers_and_utf8_bom(self):
        self.write(self.header[::-1], self.row[::-1])
        self.path.write_bytes(b"\xef\xbb\xbf" + self.path.read_bytes())
        result = self.run_validator(self.path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_bad_second_record_fails_without_echoing_values(self):
        row = self.row.copy()
        row[0] = "private-example-do-not-echo"
        self.write(self.header, self.row, row)
        result = self.run_validator(self.path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("line 3", result.stderr)
        self.assertNotIn(row[0], result.stdout + result.stderr)

    def test_malformed_csv_and_invalid_encoding(self):
        self.path.write_text(",".join(self.header) + '\n"unfinished', encoding="utf-8")
        self.assert_failure("malformed CSV")
        self.path.write_bytes(b"\xff\xfe\x00")
        self.assert_failure("not valid UTF-8")

    def test_missing_file(self):
        result = self.run_validator(self.path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot read CSV", result.stderr)


if __name__ == "__main__":
    unittest.main()
