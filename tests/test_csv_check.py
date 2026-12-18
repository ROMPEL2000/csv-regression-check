import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from csv_check import main


class CliTest(unittest.TestCase):
    def run_cli(self, before, after, *args):
        with tempfile.TemporaryDirectory() as folder:
            left, right = [Path(folder) / name for name in ("before.csv", "after.csv")]
            left.write_text(before, encoding="utf-8")
            right.write_text(after, encoding="utf-8")
            output, errors = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                code = main([str(left), str(right), "--key", "ticket_id", *args])
        return code, output.getvalue(), errors.getvalue()

    def test_examples(self):
        code, output, errors = self.run_cli(
            Path("examples/expected.csv").read_text(), Path("examples/actual.csv").read_text()
        )
        self.assertEqual((code, errors), (1, ""))
        result = json.loads(output)
        self.assertEqual(result["added_rows"], ["003"])
        self.assertEqual(result["removed_rows"], ["002"])
        self.assertEqual(result["changed_rows"], {"001": {"status": {"expected": "new", "actual": "assigned"}}})
        self.assertEqual(result["matched_rows_without_shared_value_changes"], 1)

    def test_equivalent_reorder_bom_and_semicolon(self):
        code, _, errors = self.run_cli(
            "\ufeffticket_id;status\n001;new\n002;open\n",
            "status;ticket_id\nopen;002\nnew;001\n", "--delimiter", ";"
        )
        self.assertEqual((code, errors), (0, ""))

    def test_invalid_export(self):
        before = "ticket_id,status\n001,new\n"
        for after, message in [
            ("ticket_id,status\n001,new\n001,new\n", "after.csv:3: duplicate key '001'"),
            ("ticket_id,status\n001\n", "after.csv:2: expected 2 fields"),
            ("ticket_id,status\n,new\n", "blank key"),
            ("id,status\n001,new\n", "key column"),
        ]:
            with self.subTest(message=message):
                code, output, errors = self.run_cli(before, after)
                self.assertEqual((code, output), (2, ""))
                self.assertIn(message, errors)

    def test_schema_difference(self):
        code, output, errors = self.run_cli("ticket_id,status\n001,new\n", "ticket_id,owner\n001,qa\n")
        result = json.loads(output)
        self.assertEqual((code, errors), (1, ""))
        self.assertEqual(result["added_columns"], ["owner"])
        self.assertEqual(result["removed_columns"], ["status"])
        self.assertEqual(result["changed_rows"], {})
