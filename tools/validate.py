#!/usr/bin/env python3
"""
Validate ADEF documents.

    python tools/validate.py                 validate everything in examples/
    python tools/validate.py --all           the same, spelled out
    python tools/validate.py my-agent.json   validate the given files

The schema is taken from the document's 'x-sc-schema' key; without it, the
agent definition schema is used. UUID and date-time formats are enforced.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import jsonschema  # noqa: F401
except ImportError:
    sys.exit("Install jsonschema first:  pip install jsonschema")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from adef import validate  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ADEF documents")
    parser.add_argument("files", nargs="*", type=Path, help="Files to validate (default: examples/)")
    parser.add_argument("--all", action="store_true", help="Validate everything in examples/")
    args = parser.parse_args()

    files = list(args.files)
    if args.all or not files:
        files += sorted((ROOT / "examples").glob("*.json"))
    if not files:
        print("No files to validate")
        return 1

    failed = 0
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        errors = validate(data, strict_formats=True)
        schema = data.get("x-sc-schema", "agent.schema.json")
        print(f"  {'FAIL' if errors else 'PASS'}  {path.name}  ({schema})")
        for error in errors:
            print(f"        {error}")
        failed += bool(errors)

    print(f"\n{len(files) - failed} valid, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
