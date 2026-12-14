"""
adef.outcomes — outcome verification rules that JSON Schema cannot express.

The schema enforces the shape of a record, and that a definitive verdict cites
at least one observation that did not come from the agent. Everything that
compares times, identities or documents is checked here (SPECIFICATION §AA.5).

    check_contracts(definition)                       rules within a definition
    check_record(record)                              rules within a record
    check_record(record, definition, previous=...)    also against other documents
    definition_digest(definition)                     value for agent_definition_digest

Every check returns a list of error strings; an empty list means no problem was
found. Passing means the record is internally consistent. It does not prove that
the evidence is genuine. Signatures are verified by `adef.signing`.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timedelta
from typing import Any

DEFINITIVE = ("verified", "not_achieved")


def parse_time(value: Any) -> datetime | None:
    """Parse an RFC 3339 timestamp with offset; None if it is not one."""
    if not isinstance(value, str) or len(value) < 20 or value[10] not in "Tt":
        return None
    text = value.upper()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    # Python < 3.11 only accepts 3 or 6 fractional digits.
    head, offset = text[:19], text[19:]
    if offset.startswith("."):
        digits = len(offset[1:]) - len(offset[1:].lstrip("0123456789"))
        head += "." + offset[1:1 + digits][:6].ljust(6, "0")
        offset = offset[1 + digits:]
    try:
        parsed = datetime.fromisoformat(head + offset)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


# ── RFC 8785 canonical JSON ────────────────────────────────────────────────

def _number(value: int | float) -> str:
    """Serialise a number the way ECMAScript (and so RFC 8785) does."""
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("NaN and Infinity are not valid JSON")
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    mantissa, _, exponent = repr(abs(value)).partition("e")
    whole, _, fraction = mantissa.partition(".")
    fraction = "" if fraction == "0" else fraction
    digits = (whole + fraction).lstrip("0")
    point = len(whole) + int(exponent or 0)
    if whole == "0":
        point -= len(whole + fraction) - len(digits)
    digits = digits.rstrip("0")
    if 0 < point <= 21:
        if len(digits) <= point:
            return sign + digits.ljust(point, "0")
        return f"{sign}{digits[:point]}.{digits[point:]}"
    if -6 < point <= 0:
        return f"{sign}0.{'0' * -point}{digits}"
    tail = f".{digits[1:]}" if len(digits) > 1 else ""
    return f"{sign}{digits[0]}{tail}e{'+' if point > 0 else '-'}{abs(point - 1)}"


def canonical_json(value: Any) -> str:
    """Serialise *value* as RFC 8785 (JCS) canonical JSON."""
    if value is None or isinstance(value, (bool, str)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (int, float)):
        return _number(value)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(map(canonical_json, value)) + "]"
    if isinstance(value, dict):
        keys = sorted(value, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(f"{canonical_json(k)}:{canonical_json(value[k])}" for k in keys) + "}"
    raise TypeError(f"not a JSON value: {type(value).__name__}")


def unsigned(document: dict[str, Any]) -> dict[str, Any]:
    """
    The document as it is signed and digested: without `signature` and
    `signatures` at the root and in `provenance`, and without `provenance`
    if nothing else is left in it (SPECIFICATION §AC).
    """
    fields = ("signature", "signatures")
    plain = {k: v for k, v in document.items() if k not in fields}
    provenance = plain.get("provenance")
    if isinstance(provenance, dict) and any(k in provenance for k in fields):
        rest = {k: v for k, v in provenance.items() if k not in fields}
        if rest:
            plain["provenance"] = rest
        else:
            del plain["provenance"]
    return plain


def document_digest(document: dict[str, Any]) -> str:
    """
    SHA-256 over the canonical JSON of the document without its signature
    fields, so that signing it, or signing it again, does not change the digest.
    """
    return "sha256:" + hashlib.sha256(canonical_json(unsigned(document)).encode("utf-8")).hexdigest()


definition_digest = document_digest  # the value for agent_definition_digest


# ── checks ─────────────────────────────────────────────────────────────────

def _same(a: Any, b: Any) -> bool:
    """Compare UUIDs without regard to case."""
    return isinstance(a, str) and isinstance(b, str) and a.lower() == b.lower()


def _window_errors(window: dict[str, Any], where: str) -> list[str]:
    closes = window.get("closes_after_seconds")
    if closes is not None and window.get("opens_after_seconds", 0) > closes:
        return [f"{where}: opens_after_seconds is later than closes_after_seconds"]
    return []


def check_contracts(definition: dict[str, Any]) -> list[str]:
    """Check agent.outcome_contracts[] of a schema-valid agent definition."""
    errors: list[str] = []
    seen: set[str] = set()
    for i, contract in enumerate(definition.get("agent", {}).get("outcome_contracts", [])):
        where = f"agent.outcome_contracts[{i}]"
        if contract["id"] in seen:
            errors.append(f"{where}: duplicate contract id '{contract['id']}'")
        seen.add(contract["id"])
        errors += _window_errors(contract.get("window", {}), f"{where}.window")
    return errors


def check_record(
    record: dict[str, Any],
    definition: dict[str, Any] | None = None,
    previous: dict[str, Any] | None = None,
) -> list[str]:
    """
    Check a schema-valid outcome verification record.

    definition: the agent definition that was executed. Needed to resolve
                contract_id; without it, contract-dependent rules are skipped.
    previous:   the record named by supersedes, if it is at hand.
    """
    errors: list[str] = []
    evidence = record.get("evidence", [])

    times: dict[str, datetime | None] = {
        "run_started_at": parse_time(record["run_started_at"]),
        "verified_at": parse_time(record["verified_at"]),
    }
    if "run_ended_at" in record:
        times["run_ended_at"] = parse_time(record["run_ended_at"])
    if "run_contract" in record:
        times["run_contract.declared_at"] = parse_time(record["run_contract"]["declared_at"])
    for i, item in enumerate(evidence):
        times[f"evidence[{i}].observed_at"] = parse_time(item["observed_at"])
    bad = [name for name, value in times.items() if value is None]
    if bad:
        return [f"{name}: not a valid RFC 3339 timestamp" for name in bad]

    started, verified_at = times["run_started_at"], times["verified_at"]
    ended = times.get("run_ended_at")
    if ended and ended < started:
        errors.append("run_ended_at is before run_started_at")
    if verified_at < started:
        errors.append("verified_at is before run_started_at")
    for i in range(len(evidence)):
        if times[f"evidence[{i}].observed_at"] > verified_at:
            errors.append(f"evidence[{i}].observed_at is after verified_at")

    verifier = record["verifier"]
    if _same(verifier["id"].removeprefix("urn:uuid:"), record["agent_id"]) or _same(
        verifier.get("agent_id"), record["agent_id"]
    ):
        errors.append("verifier is the agent that executed the run")

    if _same(record.get("supersedes"), record["verification_id"]):
        errors.append("record supersedes itself")

    contract = record.get("run_contract")
    if contract and times["run_contract.declared_at"] >= started:
        errors.append("run_contract.declared_at is not before run_started_at")

    if definition is not None:
        errors += _definition_errors(record, definition)
        if "contract_id" in record:
            matches = [c for c in definition.get("agent", {}).get("outcome_contracts", [])
                       if c["id"] == record["contract_id"]]
            if matches:
                contract = matches[0]
            else:
                errors.append(f"contract_id '{record['contract_id']}' is not in the agent definition")

    if contract:
        errors += _contract_errors(record, contract, times)
    if previous is not None:
        errors += _supersedes_errors(record, previous)
    return errors


def _definition_errors(record: dict, definition: dict) -> list[str]:
    errors = []
    if not _same(definition.get("agent_id"), record["agent_id"]):
        errors.append("agent_id does not match the agent definition")
    version = definition.get("agent", {}).get("version")
    if version is not None and record.get("agent_version") != version:
        errors.append(f"agent_version must be '{version}', the version of the agent definition")
    digest = record.get("agent_definition_digest")
    if digest is not None and digest != definition_digest(definition):
        errors.append("agent_definition_digest does not match the agent definition")
    return errors


def _contract_errors(record: dict, contract: dict, times: dict) -> list[str]:
    errors = []
    window = contract.get("window")
    ended = times.get("run_ended_at")
    if "run_contract" in record:
        errors += _window_errors(window or {}, "run_contract.window")
    if window and not ended:
        errors.append("run_ended_at is required because the contract declares a window")
        return errors
    if record["verdict"] not in DEFINITIVE:
        return errors

    declared = [
        times[f"evidence[{i}].observed_at"] for i, item in enumerate(record["evidence"])
        if (item["source"], item["source_type"]) == (contract["source"], contract["source_type"])
    ]
    if not declared:
        errors.append(f"no evidence from the declared source '{contract['source']}' ({contract['source_type']})")
        return errors

    usable = [t for t in declared if t >= times["run_started_at"]]
    if not usable:
        errors.append("the declared source was only observed before the run started")
        return errors
    if window:
        if "closes_after_seconds" in window:
            closes = ended + timedelta(seconds=window["closes_after_seconds"])
            usable = [t for t in usable if t <= closes]
        if record["verdict"] == "not_achieved":
            opens = ended + timedelta(seconds=window.get("opens_after_seconds", 0))
            usable = [t for t in usable if t >= opens]
        if not usable:
            errors.append(
                f"verdict '{record['verdict']}' needs an observation of the declared source inside the "
                "verification window; otherwise the verdict is 'unable_to_confirm'"
            )
    return errors


def _supersedes_errors(record: dict, previous: dict) -> list[str]:
    errors = []
    if not _same(record.get("supersedes"), previous.get("verification_id")):
        errors.append("supersedes does not name the previous record")
    for key in ("agent_id", "run_id"):
        if not _same(record.get(key), previous.get(key)):
            errors.append(f"{key} differs from the superseded record")
    for key in ("agent_version", "contract_id", "run_contract"):
        if record.get(key) != previous.get(key):
            errors.append(f"{key} differs from the superseded record")
    before, after = parse_time(previous.get("verified_at")), parse_time(record["verified_at"])
    if before and after and after < before:
        errors.append("verified_at is before that of the superseded record")
    return errors
