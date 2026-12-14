#!/usr/bin/env python3
"""
ADEF Conformance Test Suite Runner
===================================
Tests that:
  - every file under tests/conformance/valid/             is accepted
  - every file under tests/conformance/invalid/           is rejected by JSON Schema
  - every file under tests/conformance/invalid-semantic/  passes JSON Schema, but is
    rejected by the additional rules of SPECIFICATION §AA.5

Usage (from repo root):
    python tools/test_conformance.py

Exit code 0 = all assertions passed.
Exit code 1 = one or more assertions failed.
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

from adef import schema_errors, validate  # noqa: E402


def accepted(data: dict) -> tuple[bool, str]:
    errors = validate(data, strict_formats=True)
    return not errors, "; ".join(errors)


def rejected(data: dict) -> tuple[bool, str]:
    errors = schema_errors(data, strict_formats=True)
    return bool(errors), errors[0][:70] if errors else "expected rejection, but it passed"


def rejected_semantically(data: dict) -> tuple[bool, str]:
    errors = schema_errors(data)
    if errors:
        return False, f"should pass JSON Schema, but: {errors[0]}"
    errors = validate(data)
    return bool(errors), errors[0][:70] if errors else "expected rejection, but it passed"


SUITES = [
    ("valid", "must-pass", accepted),
    ("invalid", "must-reject (JSON Schema)", rejected),
    ("invalid-semantic", "must-reject (semantic rules)", rejected_semantically),
]


def run() -> int:
    passed = failed = 0
    print("\n── ADEF  conformance suite")
    for directory, title, check in SUITES:
        print(f"  ├─ {title}")
        paths = sorted((ROOT / "tests" / "conformance" / directory).glob("*.json"))
        if not paths:
            print(f"  │  FAIL  no fixtures in {directory}/")
            failed += 1
        for path in paths:
            ok, detail = check(json.loads(path.read_text(encoding="utf-8")))
            print(f"  │  {'✓' if ok else 'FAIL'}  {path.name}" + (f"  [{detail}]" if detail else ""))
            passed += ok
            failed += not ok

    total = passed + failed
    print("  └─" + "─" * 56)
    print(f"  {'FAILURES' if failed else 'ALL GOOD'}  —  {passed}/{total} assertions passed\n")
    return 1 if failed else 0


if __name__ == "__main__":
    argparse.ArgumentParser(description="ADEF Conformance Test Runner").parse_args()
    sys.exit(run())
