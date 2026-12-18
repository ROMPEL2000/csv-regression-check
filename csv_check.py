"""Compare expected and actual CSV exports by a unique row key."""

import argparse
import csv
import json
from pathlib import Path
import sys


class InputError(ValueError):
    pass


def read_export(path, key, delimiter):
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, delimiter=delimiter, strict=True)
            header = next(reader, [])
            if not header or any(not name.strip() for name in header):
                raise InputError(f"{path}: missing or blank column name")
            if len(set(header)) != len(header):
                raise InputError(f"{path}: duplicate column name")
            if key not in header:
                raise InputError(f"{path}: key column {key!r} not found")
            rows = {}
            for values in reader:
                if not values:
                    continue
                if len(values) != len(header):
                    raise InputError(f"{path}:{reader.line_num}: expected {len(header)} fields, got {len(values)}")
                row = dict(zip(header, values))
                identity = row[key]
                if not identity.strip():
                    raise InputError(f"{path}:{reader.line_num}: blank key {key!r}")
                if identity in rows:
                    raise InputError(f"{path}:{reader.line_num}: duplicate key {identity!r}")
                rows[identity] = row
            return set(header), rows
    except (OSError, UnicodeError, csv.Error) as error:
        raise InputError(f"{path}: {error}") from error


def compare(expected, actual, key, delimiter=","):
    before_header, before = read_export(expected, key, delimiter)
    after_header, after = read_export(actual, key, delimiter)
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    shared = sorted((before_header & after_header) - {key})
    common = before.keys() & after.keys()
    changed = {}
    for identity in sorted(common):
        edits = {column: {"expected": before[identity][column], "actual": after[identity][column]}
                 for column in shared if before[identity][column] != after[identity][column]}
        if edits:
            changed[identity] = edits
    return {
        "added_columns": sorted(after_header - before_header),
        "removed_columns": sorted(before_header - after_header),
        "added_rows": added,
        "removed_rows": removed,
        "changed_rows": changed,
        "matched_rows_without_shared_value_changes": len(common) - len(changed),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected", type=Path)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--key", required=True, help="Name of the unique key column")
    parser.add_argument("--delimiter", choices=[",", ";"], default=",")
    args = parser.parse_args(argv)
    try:
        result = compare(args.expected, args.actual, args.key, args.delimiter)
    except InputError as error:
        print(f"CSV input error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(any(result[name] for name in (
        "added_columns", "removed_columns", "added_rows", "removed_rows", "changed_rows"
    )))


if __name__ == "__main__":
    raise SystemExit(main())
