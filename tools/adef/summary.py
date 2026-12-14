"""
adef.summary — outcome summaries (SPECIFICATION §AD).

A summary counts the outcome verification records of one agent for one
outcome contract over a period. It also carries a digest of the records it
counts, so that anyone who holds the same records can recompute it.

    summarize(records, agent_id=..., contract_id=..., ...)   build a summary
    check_summary(summary)                                    rules within a summary
    check_summary(summary, records, definition)               also recount the records
    records_digest(records)                                   value for records_digest

Every check returns a list of error strings; an empty list means no problem
was found. A summary that passes agrees with the records it was given. It
says nothing about runs for which nobody made a record, except through
`runs_total`, which is the issuer's own statement.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable

from .outcomes import _same, canonical_json, check_record, document_digest, parse_time

VERDICTS = ("verified", "not_achieved", "unable_to_confirm")
VERSION = "3.5.0"


def records_digest(records: Iterable[dict[str, Any]]) -> str:
    """SHA-256 over the canonical JSON of the sorted digests of *records*."""
    digests = sorted(document_digest(record) for record in records)
    return "sha256:" + hashlib.sha256(canonical_json(digests).encode("utf-8")).hexdigest()


def counted_records(
    records: Iterable[dict[str, Any]],
    agent_id: str,
    contract_id: str,
    start: datetime,
    end: datetime,
    agent_version: str | None = None,
    definition: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """
    The records a summary counts, and what is wrong with them.

    A record is counted if it is for this agent and contract, its run started
    in the period, and no other record in *records* supersedes it.
    """
    records = list(records)
    superseded = {str(r["supersedes"]).lower() for r in records if isinstance(r.get("supersedes"), str)}
    counted, errors, runs = [], [], {}
    for record in records:
        started = parse_time(record.get("run_started_at"))
        if not _same(record.get("agent_id"), agent_id) or record.get("contract_id") != contract_id:
            continue
        if agent_version is not None and record.get("agent_version") != agent_version:
            continue
        if started is None or not start <= started < end:
            continue
        identifier = str(record.get("verification_id", "")).lower()
        if identifier in superseded:
            continue
        for error in check_record(record, definition):
            errors.append(f"record {identifier}: {error}")
        run = str(record.get("run_id", "")).lower()
        if run in runs:
            errors.append(f"run {run} has two current records: {runs[run]} and {identifier}")
        runs[run] = identifier
        counted.append(record)
    return counted, errors


def summarize(
    records: Iterable[dict[str, Any]],
    *,
    agent_id: str,
    contract_id: str,
    period_start: str,
    period_end: str,
    runs_total: int,
    issuer: dict[str, str],
    agent_version: str | None = None,
    definition: dict[str, Any] | None = None,
    records_uri: str | None = None,
    summary_id: str | None = None,
    issued_at: str | None = None,
) -> dict[str, Any]:
    """
    Build an outcome summary from *records*. Raises ValueError if the records
    are inconsistent or the result would break a rule of §AD.
    """
    start, end = parse_time(period_start), parse_time(period_end)
    if start is None or end is None:
        raise ValueError("period_start and period_end must be RFC 3339 timestamps with an offset")
    counted, errors = counted_records(records, agent_id, contract_id, start, end, agent_version, definition)
    if errors:
        raise ValueError("; ".join(errors))
    summary: dict[str, Any] = {
        "sc_standard": "SC-006",
        "sc_version": VERSION,
        "summary_id": summary_id or str(uuid.uuid4()),
        "agent_id": agent_id,
    }
    if agent_version is not None:
        summary["agent_version"] = agent_version
    summary["contract_id"] = contract_id
    for contract in (definition or {}).get("agent", {}).get("outcome_contracts", []):
        if contract.get("id") == contract_id:
            summary["expected_outcome"] = contract["expected_outcome"]
    summary["period"] = {"start": period_start, "end": period_end}
    summary["runs_total"] = runs_total
    summary["verdicts"] = {v: sum(r.get("verdict") == v for r in counted) for v in VERDICTS}
    summary["records_digest"] = records_digest(counted)
    if records_uri:
        summary["records_uri"] = records_uri
    summary["issuer"] = issuer
    summary["issued_at"] = issued_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    errors = check_summary(summary, definition=definition)
    if errors:
        raise ValueError("; ".join(errors))
    return summary


def check_summary(
    summary: dict[str, Any],
    records: Iterable[dict[str, Any]] | None = None,
    definition: dict[str, Any] | None = None,
) -> list[str]:
    """
    Check an outcome summary that is valid against its schema. With *records*
    the counts and the digest are recomputed; with *definition* the contract
    is resolved and each record is checked against it.
    """
    errors: list[str] = []
    start, end = parse_time(summary["period"]["start"]), parse_time(summary["period"]["end"])
    issued = parse_time(summary["issued_at"])
    if start is None or end is None or issued is None:
        return ["period.start, period.end and issued_at must be RFC 3339 timestamps with an offset"]
    if not start < end:
        errors.append("period.start is not before period.end")
    if issued < end:
        errors.append("issued_at is before period.end: the period was not over")
    verdicts = summary["verdicts"]
    if sum(verdicts[v] for v in VERDICTS) > summary["runs_total"]:
        errors.append("the verdict counts add up to more than runs_total")

    if definition is not None:
        if not _same(definition.get("agent_id"), summary["agent_id"]):
            errors.append("agent_id differs from the agent definition")
        version = definition.get("agent", {}).get("version")
        if "agent_version" in summary and summary["agent_version"] != version:
            errors.append(f"agent_version is not '{version}', the version of the agent definition")
        contracts = [c for c in definition.get("agent", {}).get("outcome_contracts", [])
                     if c.get("id") == summary["contract_id"]]
        if not contracts:
            errors.append(f"the agent definition has no outcome contract '{summary['contract_id']}'")
        elif summary.get("expected_outcome") not in (None, contracts[0].get("expected_outcome")):
            errors.append("expected_outcome differs from the contract in the agent definition")

    if records is not None and not errors:
        counted, record_errors = counted_records(
            records, summary["agent_id"], summary["contract_id"], start, end,
            summary.get("agent_version"), definition)
        errors += record_errors
        for verdict in VERDICTS:
            found = sum(record.get("verdict") == verdict for record in counted)
            if found != verdicts[verdict]:
                errors.append(f"verdicts.{verdict} is {verdicts[verdict]}, but the records give {found}")
        if records_digest(counted) != summary["records_digest"]:
            errors.append("records_digest does not match the records")
    return errors
