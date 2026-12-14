"""
adef — ADEF (SC-006) Python Reference Implementation
=====================================================
Load, validate, and convert Agent Definition and Exchange Format documents.

Quick start
-----------
    from adef import load, validate

    agent = load("my-agent.json")          # loads + validates
    errors = validate({"sc_standard": "SC-006", ...})  # returns list of error strings

Converters (stub implementations — wire up your own runtime):
    from adef.converters import to_langgraph, to_crewai

    graph_config  = to_langgraph(agent)
    crew_config   = to_crewai(agent)

Outcome verification (SPECIFICATION §AA):
    from adef.outcomes import check_record

    problems = check_record(record, definition=agent)

CLI
---
    python -m adef validate my-agent.json
    python -m adef convert  my-agent.json --target langgraph
    python -m adef info     my-agent.json
    python -m adef check-outcome record.json --definition my-agent.json

The package was called `aaif` up to 3.4; `import aaif` still works in 3.x.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

from . import outcomes

_SCHEMA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "schema",
)

X_SC_SCHEMA_KEY = "x-sc-schema"
_COMMENT_KEY = "_comment"

# ── lazy schema cache ──────────────────────────────────────────────────────

_schemas: dict[str, dict] | None = None


def _get_schemas() -> dict[str, dict]:
    global _schemas
    if _schemas is None:
        _schemas = {}
        if os.path.isdir(_SCHEMA_DIR):
            import glob
            for path in glob.glob(os.path.join(_SCHEMA_DIR, "*.schema.json")):
                name = os.path.basename(path)
                with open(path, encoding="utf-8") as f:
                    _schemas[name] = json.load(f)
    return _schemas


_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


def _format_checker():
    """Enforce the two formats ADEF relies on, without extra dependencies."""
    from jsonschema import FormatChecker  # type: ignore
    checker = FormatChecker(formats=())
    checker.checkers = {
        "uuid": (lambda v: not isinstance(v, str) or bool(_UUID.fullmatch(v)), ()),
        "date-time": (lambda v: not isinstance(v, str) or outcomes.parse_time(v) is not None, ()),
    }
    return checker


# ── public API ─────────────────────────────────────────────────────────────

def validate(data: dict[str, Any], strict_formats: bool = False) -> list[str]:
    """
    Validate *data* against the appropriate ADEF schema.

    Returns a list of human-readable error strings.
    An empty list means the document is valid.

    The schema is selected by the 'x-sc-schema' key in *data*. Without it, an
    outcome record or summary is recognised by its identifier, and anything
    else is taken to be an agent definition. Outcome contracts, outcome verification
    records and outcome summaries are also checked against the rules of
    SPECIFICATION §AA.5 and §AD that can be decided from the document alone.

    strict_formats: also enforce `format: uuid` and `format: date-time`.
    JSON Schema treats formats as annotations, so this is off by default and
    documents accepted by 3.4 stay accepted.
    """
    errors = schema_errors(data, strict_formats)
    if errors:
        return errors
    name = _schema_name(data)
    if name == "agent.schema.json":
        return outcomes.check_contracts(data)
    if name == "outcome-verification.schema.json":
        return outcomes.check_record(data)
    if name == "outcome-summary.schema.json":
        from . import summary
        return summary.check_summary(data)
    return []


def _schema_name(data: dict[str, Any]) -> str:
    # Default to the agent definition, the primary document type. Do NOT rely on
    # alphabetical order: sibling schemas (agent-state) would shadow it.
    if X_SC_SCHEMA_KEY in data:
        return data[X_SC_SCHEMA_KEY]
    # The two outcome document types are recognised by their identifier.
    if "summary_id" in data:
        return "outcome-summary.schema.json"
    if "verification_id" in data:
        return "outcome-verification.schema.json"
    return "agent.schema.json"


def schema_errors(data: dict[str, Any], strict_formats: bool = False) -> list[str]:
    """Errors from JSON Schema alone, without the rules of SPECIFICATION §AA.5."""
    schemas = _get_schemas()
    if not schemas:
        raise RuntimeError(
            f"No *.schema.json files found in {_SCHEMA_DIR}. "
            "Run this from the repo root or install the adef package properly."
        )
    schema_name = _schema_name(data)
    if schema_name not in schemas:
        return [f"Schema '{schema_name}' not found. Available: {sorted(schemas)}"]

    cleaned = {k: v for k, v in data.items() if k not in (X_SC_SCHEMA_KEY, _COMMENT_KEY)}

    try:
        from jsonschema import Draft202012Validator  # type: ignore
    except ImportError:
        return _minimal_errors(cleaned, schemas[schema_name])
    validator = Draft202012Validator(
        schemas[schema_name], format_checker=_format_checker() if strict_formats else None)
    errors = sorted(validator.iter_errors(cleaned), key=lambda e: [str(p) for p in e.path])
    return [f"{list(e.path)}: {e.message}" for e in errors]


def _minimal_errors(data: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    """Required root fields only, for use without the jsonschema package."""
    missing = [f"Missing required field: {key}" for key in schema["required"] if key not in data]
    if "agent" in data:
        if not isinstance(data["agent"], dict):
            return missing + ["'agent' must be an object"]
        missing += [f"Missing required field: agent.{key}" for key in ("name", "goal")
                    if key not in data["agent"]]
    return missing


def load(path: str) -> dict[str, Any]:
    """
    Load an ADEF document from *path*, validate it, and return the parsed dict.

    Raises ValueError if validation fails.
    Raises FileNotFoundError if the file does not exist.
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    errors = validate(data)
    if errors:
        lines = "\n  ".join(errors)
        raise ValueError(f"ADEF validation failed for {path}:\n  {lines}")
    return data


def loads(text: str) -> dict[str, Any]:
    """
    Load and validate an ADEF document from a JSON string.
    Raises ValueError if validation fails.
    """
    data = json.loads(text)
    errors = validate(data)
    if errors:
        lines = "\n  ".join(errors)
        raise ValueError(f"ADEF validation failed:\n  {lines}")
    return data


def info(data: dict[str, Any]) -> dict[str, Any]:
    """
    Return a summary dict of the agent definition.

    Keys: name, goal, sc_version, status, provider, model, tool_count,
          memory_count, roles, capabilities_required, conformance_level.
    """
    agent = data.get("agent", {})
    model = agent.get("model", {})
    orch = agent.get("orchestration", {})

    tool_count = len(agent.get("tools", []))
    memory_count = len(agent.get("memory", []))
    required_caps = agent.get("required_capabilities", [])
    constraints = agent.get("constraints", [])

    # Infer conformance level heuristically
    level = "Core"
    if tool_count > 0 and any(
        t.get("parameters_schema") for t in agent.get("tools", [])
    ):
        level = "Tooled"
    if constraints:
        level = "Portable"
    if orch.get("role") in ("orchestrator", "router"):
        level = "Multi-agent"
    compliance = agent.get("compliance", {})
    telemetry = agent.get("telemetry", {})
    evaluation = agent.get("evaluation", {})
    if telemetry.get("tracing") and evaluation.get("metrics"):
        level = "Observable"
    if compliance.get("audit_log") and compliance.get("safety_level") in ("strict", "regulated"):
        level = "Enterprise"
    if required_caps and any("state." in c for c in required_caps):
        level = "Stateful"

    return {
        "name": agent.get("name"),
        "goal": agent.get("goal"),
        "sc_version": data.get("sc_version", "unknown"),
        "status": data.get("status", "active"),
        "provider": model.get("provider"),
        "model": model.get("preferred"),
        "tool_count": tool_count,
        "memory_count": memory_count,
        "roles": [orch.get("role")] if orch.get("role") else [],
        "capabilities_required": required_caps,
        "conformance_level": level,
    }
