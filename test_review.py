"""Exercise the command line using disposable, fictional inventories."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HEADER = "ref,role,enabled,enrolled,enforced,exception_until\n"
DAY = "2026-12-13"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "private-fixture.csv"

    def invoke(self, *, day=DAY, json_mode=True):
        args = [sys.executable, "review.py", str(self.path), "--as-of", day]
        if json_mode:
            args.append("--json")
        result = subprocess.run(
            args, cwd=ROOT, check=False, capture_output=True, text=True, timeout=15
        )
        output = result.stdout + result.stderr
        self.assertNotIn(self.path.name, output)
        self.assertNotIn(str(self.path.parent), output)
        self.assertNotRegex(output, r"A-\d{4}|PRIVATE-MARKER|Traceback")
        return result

    def report(self, rows, *, code=1, day=DAY):
        self.path.write_text(HEADER + rows, encoding="utf-8")
        result = self.invoke(day=day)
        self.assertEqual(result.returncode, code, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(sum(data["counts"].values()), data["enabled"])
        self.assertEqual(data["counts"]["covered"], data["covered"])
        return data

    def assert_invalid(self, **kwargs):
        result = self.invoke(**kwargs)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout.strip(), "Invalid input produced a report")
        self.assertTrue(result.stderr.strip())

    def test_only_enabled_accounts_contribute_to_coverage(self):
        data = self.report(
            "A-0001,admin,yes,yes,yes,\nA-0002,admin,no,no,no,\n",
            code=0,
        )
        self.assertEqual((data["enabled"], data["disabled"]), (1, 1))
        self.assertEqual(data["coverage_percent"], 100)
        self.assertEqual(data["admin_uncovered"], 0)

    def test_no_enabled_accounts_is_not_a_pass(self):
        data = self.report("A-0001,admin,no,yes,yes,\n")
        self.assertEqual(data["enabled"], 0)
        self.assertIsNone(data["coverage_percent"])

    def test_enrollment_and_enforcement_are_both_required(self):
        data = self.report(
            "A-0001,admin,yes,yes,no,\n"
            "A-0002,member,yes,no,yes,\n"
            "A-0003,member,yes,no,no,\n"
            "A-0004,member,yes,yes,yes,\n"
        )
        self.assertEqual(data["counts"]["gap"], 3)
        self.assertEqual(data["admin_uncovered"], 1)
        self.assertEqual(data["coverage_percent"], 25)

    def test_unknown_evidence_takes_precedence_over_exceptions(self):
        data = self.report(
            "A-0001,admin,yes,unknown,no,2026-12-14\n"
            "A-0002,member,yes,yes,unknown,2026-12-12\n"
            "A-0003,member,yes,unknown,unknown,\n"
        )
        self.assertEqual(data["counts"]["unknown"], 3)
        self.assertEqual(data["admin_uncovered"], 1)
        self.assertEqual(data["coverage_percent"], 0)

    def test_exception_is_inclusive_and_never_counts_as_coverage(self):
        row = "A-0001,admin,yes,yes,no,2026-12-13\n"
        for day, outcome in [
            ("2026-12-12", "exception"),
            ("2026-12-13", "exception"),
            ("2026-12-14", "expired"),
        ]:
            with self.subTest(day=day):
                data = self.report(row, day=day)
                self.assertEqual(data["counts"][outcome], 1)
                self.assertEqual(data["admin_uncovered"], 1)
                self.assertEqual(data["coverage_percent"], 0)

    def test_text_report_also_omits_references_and_paths(self):
        self.path.write_text(HEADER + "A-0412,admin,yes,no,no,\n", encoding="utf-8")
        result = self.invoke(json_mode=False)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout.strip())

    def test_duplicate_reference_invalidates_the_whole_report(self):
        self.path.write_text(
            HEADER + "A-0012,member,yes,yes,yes,\nA-0012,admin,yes,no,no,\n",
            encoding="utf-8",
        )
        self.assert_invalid()

    def test_bad_inventory_is_rejected_without_echoing_fields(self):
        for row in [
            "PRIVATE-MARKER,admin,yes,yes,yes,",
            "A-0101,PRIVATE-MARKER,yes,yes,yes,",
            "A-0101,member,unknown,yes,yes,",
            "A-0101,member,yes,yes,PRIVATE-MARKER,",
            "A-0101,member,yes,yes,no,2026-02-29",
            "A-0101,member,yes,yes,no,20261213",
            "A-0101,member,yes,yes,no",
            "A-0101,member,yes,yes,no,,PRIVATE-MARKER",
        ]:
            with self.subTest(row=row):
                self.path.write_text(HEADER + row + "\n", encoding="utf-8")
                self.assert_invalid()

    def test_extra_header_is_rejected(self):
        self.path.write_text(
            HEADER.rstrip() + ",PRIVATE-MARKER\nA-0001,member,yes,yes,yes,,x\n",
            encoding="utf-8",
        )
        self.assert_invalid()

    def test_invalid_review_date_is_rejected(self):
        self.path.write_text(HEADER + "A-0001,admin,yes,yes,yes,\n", encoding="utf-8")
        self.assert_invalid(day="2026-02-29")

    def test_missing_file_does_not_disclose_the_path(self):
        self.assert_invalid()

    def test_invalid_encoding_does_not_print_a_decoder_traceback(self):
        self.path.write_bytes(HEADER.encode() + b"\xffPRIVATE-MARKER\n")
        self.assert_invalid()

    def test_actions_map_to_gaps_without_exposing_identity(self):
        data = self.report(
            "A-8420,admin,no,no,no,\n"
            "A-0155,member,yes,no,no,2026-12-10\n"
            "A-4196,admin,yes,yes,no,\n"
            "A-3207,member,yes,no,yes,2026-12-18\n"
            "A-1018,member,yes,unknown,no,\n"
        )
        self.assertEqual(
            data["record_numbers"],
            {"expired": [3], "gap": [4], "exception": [5], "unknown": [6]},
        )
        self.assertEqual(
            data["next_actions"],
            {
                "check_enrollment": 1,
                "check_enforcement": 1,
                "review_exception": 1,
                "verify_evidence": 1,
            },
        )

    def test_header_without_records_is_invalid(self):
        self.path.write_text(HEADER, encoding="utf-8")
        self.assert_invalid()

    def test_oversized_input_is_rejected_before_reporting(self):
        self.path.write_bytes(HEADER.encode() + b"x" * 1_048_576)
        self.assert_invalid()


if __name__ == "__main__":
    unittest.main()
