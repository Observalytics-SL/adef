"""
adef CLI — python -m adef <command> <file>

Commands:
  validate   Validate an ADEF document. Exits 0 if valid, 1 if invalid.
  info       Print a summary of an ADEF agent definition.
  convert    Convert an ADEF agent definition to a target framework config.
  import     Import a foreign agent format into ADEF.
  check-outcome
             Check an outcome verification record, optionally against the agent
             definition it refers to and the record it supersedes.
  summarize-outcomes, check-summary
             Count outcome records into an outcome summary, and check one.
  keygen, sign, verify
             Sign documents and verify their signatures (needs 'cryptography').

Examples:
  python -m adef validate  examples/invoice-chaser.json
  python -m adef info      examples/research-summarizer.json
  python -m adef convert   examples/orchestrator-pipeline.json --target langgraph
  python -m adef convert   examples/invoice-chaser.json --target crewai
  python -m adef check-outcome examples/outcome-verified.json --definition examples/invoice-chaser.json
  python -m adef summarize-outcomes records/ --definition agent.json --contract reminder-delivered \
                 --start 2026-11-01T00:00:00Z --end 2026-12-01T00:00:00Z --runs-total 40 --issuer acme
  python -m adef check-summary summary.json --records records/ --definition agent.json
  python -m adef keygen --kid acme-2026 --private key.jwk --public keys.json
  python -m adef sign   summary.json --key key.jwk
  python -m adef verify summary.json --jwks keys.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from . import validate, info as agent_info
from .outcomes import check_record


def cmd_validate(args: argparse.Namespace) -> int:
    with open(args.file, encoding="utf-8") as f:
        data = json.load(f)
    errors = validate(data, strict_formats=args.strict_formats)
    if errors:
        print(f"INVALID  {args.file}")
        for e in errors:
            print(f"  {e}")
        return 1
    else:
        print(f"VALID  {args.file}")
        return 0


def cmd_info(args: argparse.Namespace) -> int:
    with open(args.file, encoding="utf-8") as f:
        data = json.load(f)
    errors = validate(data)
    if errors:
        print(f"INVALID  {args.file}")
        for e in errors:
            print(f"  {e}")
        return 1

    summary = agent_info(data)
    col_w = max(len(k) for k in summary) + 2
    for k, v in summary.items():
        print(f"  {k:<{col_w}} {v}")
    return 0


def cmd_convert(args: argparse.Namespace) -> int:
    with open(args.file, encoding="utf-8") as f:
        data = json.load(f)
    errors = validate(data)
    if errors:
        print(f"INVALID  {args.file}")
        for e in errors:
            print(f"  {e}")
        return 1

    from . import agentspec, converters
    targets = {
        "agentspec":        lambda doc: agentspec.to_agentspec(doc, carry=not args.no_carry),
        "langgraph":        converters.to_langgraph,
        "crewai":           converters.to_crewai,
        "autogen":          converters.to_autogen,
        "openai_assistant": converters.to_openai_assistant,
    }
    target = args.target.lower()
    if target not in targets:
        print(f"Unknown target '{args.target}'. Supported: {list(targets.keys())}")
        return 1

    try:
        result = targets[target](data)
    except agentspec.ConversionError as error:
        print(f"Cannot convert {args.file}: {error}", file=sys.stderr)
        return 1

    # With --output the config is written on its own, as JSON a program can read.
    notes = sys.stderr if args.output else sys.stdout
    if args.output:
        _write_json(result["config"], args.output)
    else:
        print(f"── {target.upper()} config ──")
        print(json.dumps(result["config"], indent=2))

    if result["unmapped"]:
        if args.output:
            print(f"Not acted on by {target}: {', '.join(result['unmapped'])}", file=notes)
        else:
            print(f"\n── Unmapped ADEF fields ──")
            print(json.dumps(result["unmapped"], indent=2))

    if result["warnings"]:
        print(f"\n── Warnings ──", file=notes)
        for w in result["warnings"]:
            print(f"  ⚠  {w}", file=notes)

    return 0


def _write_json(value: Any, target: str) -> None:
    text = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    if target == "-":
        sys.stdout.write(text)
    else:
        with open(target, "w", encoding="utf-8") as f:
            f.write(text)


def cmd_import(args: argparse.Namespace) -> int:
    """Import a foreign agent format into an ADEF document (reverse of convert)."""
    if args.file == "-":
        foreign = json.load(sys.stdin)
    else:
        with open(args.file, encoding="utf-8") as f:
            foreign = json.load(f)

    from . import agentspec, converters
    notes: list[str] = []
    importers = {
        "agentspec":        lambda obj: agentspec.from_agentspec(obj, carry=not args.no_carry, warnings=notes),
        "openai_assistant": converters.from_openai_assistant,
    }
    source = args.source.lower()
    if source not in importers:
        print(f"Unknown source '{args.source}'. Supported: {list(importers.keys())}")
        return 1

    try:
        doc = importers[source](foreign)
    except agentspec.ConversionError as error:
        print(f"Cannot import {args.file}: {error}", file=sys.stderr)
        return 1
    errors = validate(doc)
    _write_json(doc, args.output or "-")
    for note in notes:
        print(f"  ⚠  {note}", file=sys.stderr)
    if errors:
        print(f"\n⚠  Imported document is INCOMPLETE (validation errors):", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1
    print(f"\n✓ Imported a valid ADEF {source} agent.", file=sys.stderr)
    return 0


def cmd_check_outcome(args: argparse.Namespace) -> int:
    """Check an outcome record on its own and against related documents."""
    docs: dict[str, dict] = {}
    expected = {"record": "outcome-verification.schema.json",
                "definition": "agent.schema.json",
                "supersedes": "outcome-verification.schema.json"}
    for role, schema in expected.items():
        path = getattr(args, role)
        if path is None:
            continue
        with open(path, encoding="utf-8") as f:
            docs[role] = json.load(f)
        errors = validate({**docs[role], "x-sc-schema": schema}, strict_formats=True)
        if errors:
            print(f"INVALID  {path}")
            for e in errors:
                print(f"  {e}")
            return 1

    record = docs["record"]
    errors = check_record(record, docs.get("definition"), docs.get("supersedes"))
    if errors:
        print(f"INCONSISTENT  {args.record}")
        for e in errors:
            print(f"  {e}")
        return 1
    print(f"CONSISTENT  {args.record}  (verdict: {record['verdict']})")
    if "contract_id" in record and "definition" not in docs:
        print("  note: contract not checked; pass --definition to resolve contract_id")
    if "supersedes" in record and "supersedes" not in docs:
        print("  note: superseded record not checked; pass --supersedes")
    return _report_signatures(record, args.jwks)


def _read(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _report_signatures(document: dict, jwks: str | None, required: bool = False) -> int:
    """Print the state of each signature. Returns 1 if they were checked and not accepted."""
    from . import signing
    count = len(signing.signatures(document))
    if not count:
        if required:
            print("  no signature in the document")
        return 1 if required else 0
    if not jwks:
        print(f"  note: {count} signature(s) not verified; pass --jwks with the keys you trust")
        return 0
    try:
        results = signing.verify(document, _read(jwks))
    except signing.SigningError as error:
        print(f"  {error}", file=sys.stderr)
        return 1
    for result in results:
        print(f"  signature  {result['status']:<12} kid={result['kid']}  alg={result['alg']}")
    return 0 if signing.accepted(results) else 1


def cmd_keygen(args: argparse.Namespace) -> int:
    from . import signing
    try:
        private, public = signing.generate_key(args.kid)
    except signing.SigningError as error:
        print(error, file=sys.stderr)
        return 1
    fd = os.open(args.private, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(private, f, indent=2)
        f.write("\n")
    _write_json({"keys": [public]}, args.public)
    print(f"Private key: {args.private} (keep it secret)   Public JWK Set: {args.public}", file=sys.stderr)
    return 0


def cmd_sign(args: argparse.Namespace) -> int:
    from . import signing
    document = _read(args.file)
    # Documents of other Schema Commons standards (an SC-014 profile, for
    # example) use the same signature format; only SC-006 is validated here.
    errors = validate(document) if document.get("sc_standard") == "SC-006" else []
    if errors:
        print(f"INVALID  {args.file}; not signed")
        for e in errors:
            print(f"  {e}")
        return 1
    try:
        signed = signing.sign(document, _read(args.key))
    except signing.SigningError as error:
        print(error, file=sys.stderr)
        return 1
    _write_json(signed, args.output or args.file)
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    document = _read(args.file)
    code = _report_signatures(document, args.jwks, required=True)
    print(("VERIFIED  " if code == 0 else "NOT VERIFIED  ") + args.file)
    return code


def _records(paths: list[str]) -> list[dict]:
    """Outcome records from files and directories; other JSON documents are skipped."""
    files: list[str] = []
    for path in paths:
        if os.path.isdir(path):
            files += sorted(os.path.join(path, name) for name in os.listdir(path) if name.endswith(".json"))
        else:
            files.append(path)
    records = [_read(path) for path in files]
    return [r for r in records if isinstance(r, dict) and "verification_id" in r and "verdict" in r]


def cmd_summarize(args: argparse.Namespace) -> int:
    from . import summary
    definition = _read(args.definition)
    try:
        result = summary.summarize(
            _records(args.records),
            agent_id=definition.get("agent_id"),
            agent_version=definition.get("agent", {}).get("version") if args.this_version else None,
            contract_id=args.contract,
            period_start=args.start,
            period_end=args.end,
            runs_total=args.runs_total,
            issuer={"type": args.issuer_type, "id": args.issuer},
            definition=definition if args.this_version else None,
            records_uri=args.records_uri,
        )
    except ValueError as error:
        print(f"Cannot summarise: {error}", file=sys.stderr)
        return 1
    errors = validate({**result, "x-sc-schema": "outcome-summary.schema.json"}, strict_formats=True)
    if errors:
        print("Cannot summarise: " + "; ".join(errors), file=sys.stderr)
        return 1
    _write_json(result, args.output or "-")
    return 0


def cmd_check_summary(args: argparse.Namespace) -> int:
    from . import summary
    document = _read(args.summary)
    errors = validate({**document, "x-sc-schema": "outcome-summary.schema.json"}, strict_formats=True)
    if errors:
        print(f"INVALID  {args.summary}")
        for e in errors:
            print(f"  {e}")
        return 1
    definition = _read(args.definition) if args.definition else None
    records = _records(args.records) if args.records else None
    errors = summary.check_summary(document, records, definition)
    if errors:
        print(f"INCONSISTENT  {args.summary}")
        for e in errors:
            print(f"  {e}")
        return 1
    counts = document["verdicts"]
    unchecked = document["runs_total"] - sum(counts.values())
    print(f"CONSISTENT  {args.summary}  ({counts['verified']} verified, {counts['not_achieved']} not achieved, "
          f"{counts['unable_to_confirm']} unable to confirm, {unchecked} of {document['runs_total']} runs not checked)")
    if records is None:
        print("  note: counts and digest not recomputed; pass --records")
    return _report_signatures(document, args.jwks)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m adef",
        description="ADEF (SC-006) reference implementation CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate an ADEF document")
    p_val.add_argument("file", help="Path to an ADEF JSON file")
    p_val.add_argument("--strict-formats", action="store_true",
                       help="Also enforce the uuid and date-time formats")

    p_info = sub.add_parser("info", help="Summarise an ADEF agent definition")
    p_info.add_argument("file", help="Path to an ADEF JSON file")

    p_conv = sub.add_parser("convert", help="Convert ADEF to a target framework")
    p_conv.add_argument("file", help="Path to an ADEF JSON file")
    p_conv.add_argument(
        "--target",
        required=True,
        choices=["agentspec", "langgraph", "crewai", "autogen", "openai_assistant"],
        help="Target format. agentspec (Open Agent Specification) converts both ways; "
             "openai_assistant is legacy: that API was shut down on 2026-08-26",
    )
    p_conv.add_argument("--output", "-o", metavar="FILE",
                        help="Write the config alone as JSON to FILE ('-' for standard output)")
    p_conv.add_argument("--no-carry", action="store_true",
                        help="agentspec only: do not embed the ADEF document in the component's metadata")

    p_imp = sub.add_parser("import", help="Import a foreign agent format into ADEF")
    p_imp.add_argument("file", help="Path to a foreign agent JSON file ('-' for standard input)")
    p_imp.add_argument(
        "--source",
        required=True,
        choices=["agentspec", "openai_assistant"],
        help="Source format: agentspec (an Open Agent Specification Agent component) or "
             "openai_assistant (legacy, for saved objects)",
    )
    p_imp.add_argument("--output", "-o", metavar="FILE",
                       help="Write the ADEF document to FILE instead of standard output")
    p_imp.add_argument("--no-carry", action="store_true",
                       help="agentspec only: do not keep the source component under 'x-agentspec'")

    p_out = sub.add_parser("check-outcome", help="Check an outcome verification record")
    p_out.add_argument("record", help="Path to an outcome verification record")
    p_out.add_argument("--definition", help="Agent definition that was executed")
    p_out.add_argument("--supersedes", help="The earlier record this one replaces")
    p_out.add_argument("--jwks", help="JWK Set with the public keys you trust; verifies the signatures")

    p_key = sub.add_parser("keygen", help="Create an Ed25519 key pair for signing")
    p_key.add_argument("--kid", required=True, help="Key id, for example a URL or 'acme-2026-12'")
    p_key.add_argument("--private", required=True, metavar="FILE", help="Where to write the private JWK")
    p_key.add_argument("--public", required=True, metavar="FILE", help="Where to write the public JWK Set")

    p_sign = sub.add_parser("sign", help="Add a signature to an ADEF document")
    p_sign.add_argument("file", help="Agent definition, outcome record or outcome summary; "
                                     "or a document of another standard that uses this format, such as an SC-014 profile")
    p_sign.add_argument("--key", required=True, help="Private Ed25519 JWK, from keygen")
    p_sign.add_argument("--output", "-o", metavar="FILE", help="Write here instead of changing the file")

    p_ver = sub.add_parser("verify", help="Verify the signatures on a document")
    p_ver.add_argument("file", help="A signed document")
    p_ver.add_argument("--jwks", required=True, help="JWK Set with the public keys you trust")

    p_sum = sub.add_parser("summarize-outcomes", help="Count outcome records into an outcome summary")
    p_sum.add_argument("records", nargs="+", help="Outcome record files, or directories of them")
    p_sum.add_argument("--definition", required=True, help="The agent definition")
    p_sum.add_argument("--contract", required=True, help="Id of the outcome contract")
    p_sum.add_argument("--start", required=True, help="Start of the period (inclusive), RFC 3339")
    p_sum.add_argument("--end", required=True, help="End of the period (exclusive), RFC 3339")
    p_sum.add_argument("--runs-total", required=True, type=int,
                       help="Runs in the period the contract applied to, with or without a record")
    p_sum.add_argument("--issuer", required=True, help="Identifier of who compiles the summary")
    p_sum.add_argument("--issuer-type", default="operator", choices=["operator", "verifier", "third_party"])
    p_sum.add_argument("--all-versions", dest="this_version", action="store_false",
                       help="Count runs of every agent version, not only the definition's")
    p_sum.add_argument("--records-uri", help="Where the records can be obtained")
    p_sum.add_argument("--output", "-o", metavar="FILE", help="Write here instead of standard output")

    p_chk = sub.add_parser("check-summary", help="Check an outcome summary")
    p_chk.add_argument("summary", help="Path to an outcome summary")
    p_chk.add_argument("--records", nargs="+", help="The records it counts; recomputes counts and digest")
    p_chk.add_argument("--definition", help="The agent definition")
    p_chk.add_argument("--jwks", help="JWK Set with the public keys you trust; verifies the signatures")

    args = parser.parse_args()
    if args.command == "validate":
        sys.exit(cmd_validate(args))
    elif args.command == "info":
        sys.exit(cmd_info(args))
    elif args.command == "convert":
        sys.exit(cmd_convert(args))
    elif args.command == "import":
        sys.exit(cmd_import(args))
    elif args.command == "check-outcome":
        sys.exit(cmd_check_outcome(args))
    else:
        commands = {"keygen": cmd_keygen, "sign": cmd_sign, "verify": cmd_verify,
                    "summarize-outcomes": cmd_summarize, "check-summary": cmd_check_summary}
        sys.exit(commands[args.command](args))


if __name__ == "__main__":
    main()
