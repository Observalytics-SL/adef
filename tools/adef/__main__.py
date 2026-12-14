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

Examples:
  python -m adef validate  examples/invoice-chaser.json
  python -m adef info      examples/research-summarizer.json
  python -m adef convert   examples/orchestrator-pipeline.json --target langgraph
  python -m adef convert   examples/invoice-chaser.json --target crewai
  python -m adef check-outcome examples/outcome-verified.json --definition examples/invoice-chaser.json
"""
from __future__ import annotations

import argparse
import json
import sys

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
    if "signature" in record:
        print("  note: signature present but not verified by this tool")
    return 0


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


if __name__ == "__main__":
    main()
