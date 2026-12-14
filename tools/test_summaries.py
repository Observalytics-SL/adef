#!/usr/bin/env python3
"""
Tests for outcome summaries (SPECIFICATION §AD) and signatures (§AC).

The signature checks need the `cryptography` package. Without it they are
skipped and the script says so.

Usage:
    python tools/test_summaries.py
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from adef import signing, summary, validate  # noqa: E402
from adef.outcomes import definition_digest, document_digest  # noqa: E402

try:
    import cryptography  # noqa: F401
    CRYPTO = True
except ImportError:
    CRYPTO = False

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


agent = example("invoice-chaser.json")
verified = example("outcome-verified.json")
not_achieved = example("outcome-not-achieved.json")
other_contract = example("outcome-unable-to-confirm.json")
records = [verified, not_achieved, other_contract]
published = example("outcome-summary.json")
keys = json.loads((ROOT / "examples" / "keys" / "example-verifier.jwks.json").read_text(encoding="utf-8"))

ARGS = dict(
    agent_id=agent["agent_id"], agent_version="1.3.0", contract_id="reminders-accepted",
    period_start="2026-12-07T00:00:00Z", period_end="2026-12-09T00:00:00Z", runs_total=2,
    issuer={"type": "verifier", "id": "urn:example:rivera-consulting:delivery-audit"},
    definition=agent, summary_id=published["summary_id"], issued_at=published["issued_at"],
    records_uri=published["records_uri"],
)

print("\nSummaries")
built = summary.summarize(records, **ARGS)
plain = {k: v for k, v in published.items() if k not in ("signatures", "x-sc-schema")}
check("summarising the example records gives the published example", built == plain)
check("only records of the contract are counted",
      built["verdicts"] == {"verified": 1, "not_achieved": 1, "unable_to_confirm": 0})
check("the published example is valid and consistent with the records",
      not validate(published, strict_formats=True)
      and not summary.check_summary(published, records, agent))
check("record order does not change the digest",
      summary.records_digest([verified, not_achieved]) == summary.records_digest([not_achieved, verified]))

narrow = summary.summarize(records, **{**ARGS, "period_end": "2026-12-08T00:00:00Z", "runs_total": 1,
                                       "issued_at": "2026-12-08T00:00:00Z"})
check("the period end is exclusive", narrow["verdicts"]["verified"] == 1 and narrow["verdicts"]["not_achieved"] == 0)

later = copy.deepcopy(not_achieved)
later.update(verification_id="9a1b2c3d-0009-4000-8000-000000000009", supersedes=not_achieved["verification_id"],
             verdict="verified", verified_at="2026-12-10T09:00:00Z")
later.pop("reason", None)
later.pop("reason_detail", None)
later["evidence"] = [{**later["evidence"][0], "observed_at": "2026-12-09T09:30:00Z"}]
recount = summary.summarize(records + [later], **{**ARGS, "issued_at": "2026-12-11T00:00:00Z"})
check("a superseded record is not counted, the one that replaces it is",
      recount["verdicts"] == {"verified": 2, "not_achieved": 0, "unable_to_confirm": 0}, recount["verdicts"])
check("the published summary no longer matches once a record is superseded",
      has(summary.check_summary(published, records + [later], agent), "records give"))

twin = {**copy.deepcopy(verified), "verification_id": "9a1b2c3d-0008-4000-8000-000000000008"}
try:
    summary.summarize(records + [twin], **{**ARGS, "runs_total": 3})
    check("two current records for one run are refused", False)
except ValueError as error:
    check("two current records for one run are refused", "two current records" in str(error))

tampered = copy.deepcopy(published)
tampered["verdicts"] = {"verified": 2, "not_achieved": 0, "unable_to_confirm": 0}
errors = summary.check_summary(tampered, records, agent)
check("changed counts are found", has(errors, "verdicts.verified is 2") and has(errors, "verdicts.not_achieved is 0"))
edited = copy.deepcopy(verified)
edited["evidence"][0]["description"] = "Edited afterwards."
check("a changed record is found through the digest",
      has(summary.check_summary(published, [edited, not_achieved], agent), "records_digest does not match"))
check("a missing record is found",
      bool(summary.check_summary(published, [verified], agent)))
check("counts above runs_total are refused",
      has(summary.check_summary({**published, "runs_total": 1}), "more than runs_total"))
check("a summary issued before the period ended is refused",
      has(summary.check_summary({**published, "issued_at": "2026-12-08T00:00:00Z"}), "before period.end"))
check("an unknown contract is refused",
      has(summary.check_summary({**published, "contract_id": "nope"}, definition=agent), "no outcome contract"))
check("a different expected_outcome is refused",
      has(summary.check_summary({**published, "expected_outcome": "Something else."}, definition=agent),
          "expected_outcome differs"))
all_versions = summary.summarize(records, **{**ARGS, "agent_version": None, "definition": None})
check("without agent_version, no version or contract text is recorded",
      "agent_version" not in all_versions and "expected_outcome" not in all_versions
      and not validate({**all_versions, "x-sc-schema": "outcome-summary.schema.json"}, strict_formats=True))

print("\nDigests and signature fields")
signed_like = copy.deepcopy(agent)
signed_like["provenance"]["signatures"] = published["signatures"]
check("adding provenance.signatures does not change the definition digest",
      definition_digest(signed_like) == definition_digest(agent))
bare = {k: v for k, v in agent.items() if k != "provenance"}
check("a provenance that only holds signatures counts as absent",
      document_digest({**bare, "provenance": {"signatures": published["signatures"]}}) == document_digest(bare))
check("signatures on a record do not change its digest",
      document_digest({**verified, "signatures": published["signatures"]}) == document_digest(verified))

print("\nSignatures")
if not CRYPTO:
    print("  cryptography is not installed: the signature checks were skipped")
else:
    check("the published example verifies with the published key",
          [r["status"] for r in signing.verify(published, keys)] == ["valid"])
    check("... and not after its counts are changed",
          [r["status"] for r in signing.verify(tampered, keys)] == ["invalid"])
    check("key order and whitespace do not matter",
          signing.accepted(signing.verify(json.loads(json.dumps(dict(reversed(published.items())), indent=7)), keys)))

    private, public = signing.generate_key("test-key-1")
    private2, public2 = signing.generate_key("test-key-2")
    signed = signing.sign(agent, private)
    check("a signed definition is still valid ADEF", not validate(signed, strict_formats=True))
    check("the signature is stored in provenance.signatures", len(signed["provenance"]["signatures"]) == 1)
    check("it verifies with the public key", signing.accepted(signing.verify(signed, public)))
    check("an untrusted key gives unknown_key, which is not accepted",
          [r["status"] for r in signing.verify(signed, public2)] == ["unknown_key"]
          and not signing.accepted(signing.verify(signed, public2)))
    forged = {**public2, "kid": "test-key-1"}
    check("another key under the same key id gives invalid",
          [r["status"] for r in signing.verify(signed, forged)] == ["invalid"])
    both = signing.sign(signed, private2)
    results = signing.verify(both, {"keys": [public, public2]})
    check("a second party can sign without breaking the first signature",
          [r["status"] for r in results] == ["valid", "valid"] and definition_digest(both) == definition_digest(agent))
    check("one trusted key is enough when the other signer is unknown",
          signing.accepted(signing.verify(both, public2)))
    again = signing.sign(both, private)
    check("signing again with the same key replaces its signature", len(again["provenance"]["signatures"]) == 2)
    changed = copy.deepcopy(both)
    changed["agent"]["constraints"] = []
    check("a change to the definition invalidates every signature",
          [r["status"] for r in signing.verify(changed, [public, public2])] == ["invalid", "invalid"])
    signed_record = signing.sign(verified, private)
    check("a record is signed at its root and stays valid",
          "signatures" in signed_record and not validate(signed_record, strict_formats=True)
          and signing.accepted(signing.verify(signed_record, public)))
    check("a summary still matches after its records were signed",
          not summary.check_summary(published, [signed_record, not_achieved], agent))
    broken = {**verified, "signatures": ["e30..AAAA", "bm90anNvbg..AAAA"]}
    check("a signature without alg and kid, or with a broken header, is malformed",
          [r["status"] for r in signing.verify(broken, public)] == ["malformed", "malformed"])
    check("a document without signatures gives no results and is not accepted",
          signing.verify(agent, public) == [] and not signing.accepted([]))
    profile = {"sc_standard": "SC-014", "subject": {"subject_type": "agent", "name": "x"}}
    signed_profile = signing.sign(profile, private)
    check("a document of another standard is signed in provenance.signatures",
          signing.accepted(signing.verify(signed_profile, public))
          and list(signed_profile["provenance"]) == ["signatures"]
          and document_digest(signed_profile) == document_digest(profile))
    try:
        signing.sign(agent, public)
        check("signing with a public key is refused", False)
    except signing.SigningError:
        check("signing with a public key is refused", True)

    print("\nCommand line")
    adef = [sys.executable, "-m", "adef"]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)

        def run(*arguments: str) -> subprocess.CompletedProcess:
            return subprocess.run([*adef, *arguments], capture_output=True, text=True, cwd=ROOT / "tools")

        done = run("keygen", "--kid", "cli-key", "--private", str(work / "key.jwk"), "--public", str(work / "keys.json"))
        check("keygen writes a private key only its owner can read",
              done.returncode == 0 and (work / "key.jwk").stat().st_mode & 0o077 == 0, done.stderr)
        done = run("summarize-outcomes", str(ROOT / "examples"), "--definition",
                   str(ROOT / "examples" / "invoice-chaser.json"), "--contract", "reminders-accepted",
                   "--start", "2026-12-07T00:00:00Z", "--end", "2026-12-09T00:00:00Z", "--runs-total", "3",
                   "--issuer", "cli-test", "--output", str(work / "summary.json"))
        made = json.loads((work / "summary.json").read_text()) if done.returncode == 0 else {}
        check("summarize-outcomes reads a directory and skips other documents",
              made.get("verdicts") == built["verdicts"] and made.get("records_digest") == built["records_digest"],
              done.stderr)
        done = run("sign", str(work / "summary.json"), "--key", str(work / "key.jwk"))
        check("sign adds a signature in place", done.returncode == 0, done.stderr)
        done = run("verify", str(work / "summary.json"), "--jwks", str(work / "keys.json"))
        check("verify accepts it", done.returncode == 0 and "VERIFIED" in done.stdout, done.stdout)
        done = run("check-summary", str(work / "summary.json"), "--records", str(ROOT / "examples"),
                   "--definition", str(ROOT / "examples" / "invoice-chaser.json"), "--jwks", str(work / "keys.json"))
        check("check-summary recounts, and reports the unchecked run",
              done.returncode == 0 and "1 of 3 runs not checked" in done.stdout, done.stdout + done.stderr)
        done = run("verify", str(work / "summary.json"), "--jwks",
                   str(ROOT / "examples" / "keys" / "example-verifier.jwks.json"))
        check("verify refuses a key it was not given", done.returncode == 1 and "unknown_key" in done.stdout)
        done = run("verify", str(ROOT / "examples" / "invoice-chaser.json"), "--jwks", str(work / "keys.json"))
        check("verify refuses an unsigned document", done.returncode == 1 and "no signature" in done.stdout)

print("\n" + "─" * 55)
if failures:
    print(f"  FAILED  —  {failures} of {checks} checks failed")
    sys.exit(1)
print(f"  ALL GOOD  —  {checks}/{checks} checks passed")
