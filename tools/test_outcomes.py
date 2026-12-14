#!/usr/bin/env python3
"""
Outcome verification tests that involve more than one document, and the
canonical JSON used for digests. Single-document rules are covered by the
fixtures in tests/conformance/ (see test_conformance.py).

Usage:
    python tools/test_outcomes.py
"""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from adef.converters import from_openai_assistant  # noqa: E402
from adef.outcomes import canonical_json, check_record, definition_digest, parse_time  # noqa: E402

failures = checks = 0


def check(name: str, ok: bool, detail: object = "") -> None:
    global failures, checks
    checks += 1
    failures += not ok
    print(f"  {'✓' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if not ok else ""))


def example(name: str) -> dict:
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def has(errors: list[str], text: str) -> bool:
    return any(text in error for error in errors)


def changed(doc: dict, **fields: object) -> dict:
    return {**copy.deepcopy(doc), **fields}


agent = example("invoice-chaser.json")
verified = example("outcome-verified.json")
failed_run = example("outcome-not-achieved.json")
early = example("outcome-unable-to-confirm.json")

print("\n── ADEF outcome verification suite")

for name, record in (("verified", verified), ("not achieved", failed_run), ("unable to confirm", early)):
    errors = check_record(record, agent)
    check(f"example '{name}' is consistent with the agent definition", not errors, errors)

# Record against definition
for name, fields, expected in [
    ("unknown contract_id", {"contract_id": "no-such-contract"}, "is not in the agent definition"),
    ("other agent", {"agent_id": "a1b2c3d4-0001-4000-8000-000000000099"}, "agent_id does not match"),
    ("other agent version", {"agent_version": "1.2.0"}, "agent_version must be"),
    ("run_ended_at missing while the contract has a window", {"run_ended_at": None}, "run_ended_at is required"),
]:
    record = changed(verified, **fields)
    record = {k: v for k, v in record.items() if v is not None}
    check(f"rejects {name}", has(check_record(record, agent), expected), check_record(record, agent))

edited = copy.deepcopy(agent)
edited["agent"]["outcome_contracts"][0]["expected_outcome"] = "At least one reminder was sent."
check("digest exposes a contract edited after the run",
      has(check_record(verified, edited), "agent_definition_digest does not match"))

# Absence before the window opens is inconclusive, presence is not
premature = changed(failed_run, verified_at="2026-12-08T09:05:01Z")
premature["evidence"][0]["observed_at"] = "2026-12-08T09:05:00Z"
check("rejects not_achieved before the window opens", has(check_record(premature, agent), "inside the verification window"))
premature["verdict"] = "verified"
check("accepts verified before the window opens", not check_record(premature, agent), check_record(premature, agent))

# A later check replaces an inconclusive one
later = changed(early, verification_id="9a1b2c3d-0004-4000-8000-000000000004",
                supersedes=early["verification_id"], verdict="verified", verified_at="2026-12-22T09:00:00Z")
del later["reason"], later["reason_detail"]
later["evidence"][0]["observed_at"] = "2026-12-22T08:58:00Z"
check("accepts a later record that supersedes an inconclusive one",
      not check_record(later, agent, early), check_record(later, agent, early))
check("rejects superseding a record of another run or contract",
      has(check_record(changed(later, supersedes=verified["verification_id"],
                               run_id=failed_run["run_id"]), agent, verified), "run_id differs"))

# RFC 8785 number and key-order rules
for value, text in [(1.0, "1"), (0.3, "0.3"), (1e-6, "0.000001"), (1e-7, "1e-7"), (1e20, "100000000000000000000"),
                    (1e21, "1e+21"), (333333333.33333329, "333333333.3333333"), (2e-3, "0.002"), (-0.0, "0")]:
    check(f"canonical number {value!r} -> {text}", canonical_json(value) == text, canonical_json(value))
check("canonical keys sort by UTF-16 code unit",
      canonical_json({"\ufb33": 1, "\U0001f600": 2, "1": 3, "\r": 4}) == '{"\\r":4,"1":3,"\U0001f600":2,"\ufb33":1}')
check("digest ignores key order and whitespace",
      definition_digest(agent) == definition_digest(dict(reversed(agent.items()))))
signed = copy.deepcopy(agent)
signed["provenance"]["signature"] = "c2lnbmF0dXJl"
check("signing a definition does not change its digest", definition_digest(signed) == definition_digest(agent))
signed["provenance"]["license"] = "MIT"
check("any other change to provenance does", definition_digest(signed) != definition_digest(agent))

# The checkpoint example carries a real checksum (§X)
state = example("invoice-chaser-checkpoint.json")
checksum = state["provenance"].pop("checksum")
check("checkpoint example checksum is correct",
      checksum == hashlib.sha256(canonical_json(state).encode("utf-8")).hexdigest())

check("timestamps need an offset and a real date",
      parse_time("2026-12-01T10:00:00.1234567+01:00") is not None
      and parse_time("2026-12-01T10:00:00") is None and parse_time("2026-13-01T10:00:00Z") is None)

# Names used up to 3.4 keep working (§AB)
carry = json.dumps({"agent": {"goal": "Old goal"}})
check("assistant metadata written as x-aaif is still read",
      from_openai_assistant({"name": "A", "metadata": {"x-aaif": carry}})["agent"]["goal"] == "Old goal")
alias = subprocess.run(
    [sys.executable, "-c",
     "import warnings\n"
     "with warnings.catch_warnings(record=True) as seen:\n"
     "    warnings.simplefilter('always')\n"
     "    import aaif, aaif.converters, adef.converters\n"
     "    from aaif import validate\n"
     "assert any(w.category is DeprecationWarning for w in seen)\n"
     "assert aaif.converters is adef.converters and aaif.validate is adef.validate\n"],
    cwd=ROOT / "tools", capture_output=True, text=True)
check("'import aaif' works and warns", alias.returncode == 0, alias.stderr[-300:])

print("  " + "─" * 55)
print(f"  {'FAILED' if failures else 'ALL GOOD'}  —  {checks - failures}/{checks} checks passed")
sys.exit(1 if failures else 0)
