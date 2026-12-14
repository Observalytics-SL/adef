#!/usr/bin/env python3
"""
Tests for the two-way converter between ADEF and Open Agent Specification
(tools/adef/agentspec.py).

The fixtures in tests/agentspec/ were written by the pyagentspec serializer
(26.3.1). When pyagentspec is installed, every exported component is also
loaded with its deserializer; without it those checks are skipped and the
script says so.

Usage:
    python tools/test_agentspec.py
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from adef import validate  # noqa: E402
from adef.agentspec import (  # noqa: E402
    ADEF_KEY, AGENTSPEC_KEY, ConversionError, from_agentspec, to_agentspec,
)

try:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from pyagentspec.serialization import AgentSpecDeserializer, AgentSpecSerializer
except ImportError:
    AgentSpecDeserializer = AgentSpecSerializer = None

failures = checks = 0


def check(name: str, ok: bool, detail: object = "") -> None:
    global failures, checks
    checks += 1
    failures += not ok
    print(f"  {'✓' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if not ok else ""))


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def library_load(component: dict):
    """Load a component with pyagentspec; returns (object, error text)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return AgentSpecDeserializer().from_json(json.dumps(component)), ""
        except Exception as error:  # the library raises several types
            return None, f"{type(error).__name__}: {error}"


ADEF_AGENTS = [
    ROOT / "examples" / name
    for name in ("invoice-chaser.json", "research-summarizer.json",
                 "code-review-swarm.json", "orchestrator-pipeline.json")
]
ADEF_AGENTS += sorted(
    path for path in (ROOT / "tests" / "conformance" / "valid").glob("*.json")
    if read(path).get("agent", {}).get("model", {}).get("preferred")
)
FIXTURES = sorted((ROOT / "tests" / "agentspec").glob("*.json"))

print(f"\nADEF → Agent Spec → ADEF ({len(ADEF_AGENTS)} documents)")
for path in ADEF_AGENTS:
    original = read(path)
    result = to_agentspec(original)
    config = json.loads(json.dumps(result["config"]))
    check(f"{path.name}: comes back identical", from_agentspec(config) == original)
    check(f"{path.name}: no Agent Spec copy is added on the way back",
          AGENTSPEC_KEY not in from_agentspec(config))
    check(f"{path.name}: a second trip gives the same component",
          to_agentspec(from_agentspec(config))["config"] == config)

    bare = to_agentspec(original, carry=False)["config"]
    check(f"{path.name}: nothing embedded when carry is off", ADEF_KEY not in bare.get("metadata", {}))
    plain = from_agentspec(bare, carry=False)
    errors = validate(plain)
    check(f"{path.name}: import without the embedded copy is valid ADEF", not errors, errors[:2])
    agent, back = original["agent"], plain["agent"]
    same_model = all(agent["model"].get(k) == back["model"].get(k)
                     for k in ("provider", "provider_id", "base_url", "preferred", "temperature", "params"))
    same_tools = [t["name"] for t in agent.get("tools", [])] == [t["name"] for t in back.get("tools", [])]
    check(f"{path.name}: name, model and tool names survive without the embedded copy",
          agent["name"] == back["name"] and same_model and same_tools)

    if AgentSpecDeserializer:
        loaded, error = library_load(config)
        ok = loaded is not None and type(loaded).__name__ == "Agent"
        ok = ok and loaded.llm_config.model_id == agent["model"]["preferred"]
        ok = ok and [t.name for t in loaded.tools] == [t["name"] for t in agent.get("tools", [])]
        check(f"{path.name}: pyagentspec loads the export", ok, error)

print(f"\nAgent Spec → ADEF → Agent Spec ({len(FIXTURES)} components)")
for path in FIXTURES:
    component = read(path)
    notes: list[str] = []
    doc = from_agentspec(component, warnings=notes)
    errors = validate(doc)
    check(f"{path.name}: import is valid ADEF", not errors, errors[:2])
    check(f"{path.name}: comes back identical", to_agentspec(doc)["config"] == component)
    plain = from_agentspec(component, carry=False)
    check(f"{path.name}: carry off leaves no Agent Spec copy", AGENTSPEC_KEY not in plain and not validate(plain))
    if AgentSpecDeserializer:
        loaded, error = library_load(to_agentspec(plain)["config"])
        check(f"{path.name}: pyagentspec loads a re-export made from the ADEF fields alone",
              loaded is not None, error)

print("\nMapping")
invoice = read(ROOT / "examples" / "invoice-chaser.json")
exported = to_agentspec(invoice)
by_name = {tool["name"]: tool for tool in exported["config"]["tools"]}
check("http tool becomes a RemoteTool that posts its parameters",
      by_name["send_email"]["component_type"] == "RemoteTool"
      and by_name["send_email"]["http_method"] == "POST"
      and by_name["send_email"]["data"]["subject"] == "{{subject}}")
check("function tool becomes a ServerTool", by_name["log_reminder_sent"]["component_type"] == "ServerTool")
check("mcp:// reference becomes a ServerTool, with a warning",
      by_name["list_overdue_invoices"]["component_type"] == "ServerTool"
      and any("list_overdue_invoices" in w for w in exported["warnings"]))
check("ADEF-only sections are reported as unmapped",
      {"memory", "outcome_contracts", "model.fallbacks"} <= set(exported["unmapped"]))
check("anthropic model becomes a generic LlmConfig",
      exported["config"]["llm_config"]["component_type"] == "LlmConfig"
      and exported["config"]["llm_config"]["api_provider"] == "anthropic")

url_tool = copy.deepcopy(invoice)
url_tool["agent"]["tools"][0]["endpoint"] = "https://accounting.example.com/mcp"
mcp = to_agentspec(url_tool)["config"]["tools"][0]
check("mcp tool with a URL becomes an MCPTool over Streamable HTTP",
      mcp["component_type"] == "MCPTool"
      and mcp["client_transport"]["component_type"] == "StreamableHTTPTransport"
      and mcp["client_transport"]["url"] == "https://accounting.example.com/mcp")
if AgentSpecDeserializer:
    loaded, error = library_load(to_agentspec(url_tool)["config"])
    check("pyagentspec loads the MCPTool export", loaded is not None, error)

shared = from_agentspec(read(ROOT / "tests" / "agentspec" / "agent-shared-transport.json"))
tools = {tool["name"]: tool for tool in shared["agent"]["tools"]}
check("shared transport ($component_ref) is resolved for both tools",
      tools["find_account"]["endpoint"] == tools["list_contacts"]["endpoint"] == "https://crm.example.com/mcp")
check("stdio transport becomes an mcp:// reference, and the tool name is made valid",
      tools["read_file"]["endpoint"] == "mcp://local_files")
check("Ollama config keeps its URL",
      shared["agent"]["model"] == {"provider": "ollama", "base_url": "http://localhost:11434",
                                   "preferred": "llama3.2"})
gateway = from_agentspec(read(ROOT / "tests" / "agentspec" / "agent-compatible-llm.json"))
check("OpenAI-compatible config becomes a custom provider",
      gateway["agent"]["model"]["provider"] == "custom"
      and gateway["agent"]["model"]["base_url"] == "https://llm-gateway.example.com/v1")

print("\nChanged in between")
config = copy.deepcopy(exported["config"])
config["system_prompt"] = "Chase overdue invoices politely. Stop after three reminders."
config["tools"].append({"component_type": "ServerTool", "id": "new", "name": "escalate",
                        "description": "Hand the case to a person.",
                        "inputs": [{"title": "invoice_id", "type": "string"}]})
notes = []
changed = from_agentspec(config, warnings=notes)
errors = validate(changed)
check("ADEF exported, changed in Agent Spec: import is valid ADEF", not errors, errors[:2])
check("... the new prompt and tool are used",
      changed["agent"]["instructions"] == config["system_prompt"]
      and changed["agent"]["tools"][-1]["name"] == "escalate")
check("... ADEF-only sections and tool settings are kept",
      changed["agent"]["memory"] == invoice["agent"]["memory"]
      and changed["agent"]["goal"] == invoice["agent"]["goal"]
      and changed["agent"]["model"]["fallbacks"] == invoice["agent"]["model"]["fallbacks"]
      and changed["agent"]["tools"][0] == invoice["agent"]["tools"][0]
      and changed["agent"]["tools"][1]["auth"] == invoice["agent"]["tools"][1]["auth"])
check("... provenance is dropped and the change is reported",
      "provenance" not in changed and len(notes) == 2)

component = read(ROOT / "tests" / "agentspec" / "agent-openai-tools.json")
doc = from_agentspec(component)
doc["agent"]["instructions"] = "Sort tickets by urgency. Draft a reply. Never promise a refund or a date."
doc["agent"]["model"]["temperature"] = 0.5
del doc["agent"]["tools"][0]["parameters_schema"]
doc["agent"]["memory"] = [{"scope": "user", "key": "tone", "content": "Formal, short sentences."}]
errors = validate(doc)
check("Agent Spec imported, changed in ADEF: still valid ADEF", not errors, errors[:2])
again = to_agentspec(doc)
out = again["config"]
check("... the new instructions and temperature are used, max_tokens kept",
      out["system_prompt"] == doc["agent"]["instructions"]
      and out["llm_config"]["default_generation_parameters"] == {"temperature": 0.5, "max_tokens": 800})
check("... a removed parameter schema is removed", out["tools"][0]["inputs"] == [])
check("... Agent Spec-only parts and identifiers are kept",
      out["toolboxes"] == component["toolboxes"] and out["id"] == "support-agent"
      and out["human_in_the_loop"] is False
      and out["tools"][1]["requires_confirmation"] is True
      and out["tools"][1]["data"] == component["tools"][1]["data"]
      and out["tools"][2]["component_type"] == "ClientTool"
      and out["llm_config"]["id"] == "support-llm")
check("... the added ADEF section travels in metadata and comes back",
      from_agentspec(out)["agent"]["memory"] == doc["agent"]["memory"])
if AgentSpecDeserializer:
    loaded, error = library_load(out)
    check("... pyagentspec loads the result", loaded is not None, error)

print("\nRefusals")
for label, bad in (
    ("a Flow component", {"component_type": "Flow", "name": "f"}),
    ("an agent without a model", {"component_type": "Agent", "name": "a", "system_prompt": "x"}),
    ("a dangling reference", {"component_type": "Agent", "name": "a", "system_prompt": "x",
                              "llm_config": {"$component_ref": "missing"}}),
):
    try:
        from_agentspec(bad)
        check(f"import refuses {label}", False)
    except ConversionError:
        check(f"import refuses {label}", True)
no_model = copy.deepcopy(invoice)
del no_model["agent"]["model"]
try:
    to_agentspec(no_model)
    check("export refuses an agent without a model", False)
except ConversionError:
    check("export refuses an agent without a model", True)

print("\nCommand line")
adef = [sys.executable, "-m", "adef"]
run = subprocess.run([*adef, "convert", str(ROOT / "examples" / "invoice-chaser.json"), "--target", "agentspec",
                      "--output", "-"], capture_output=True, text=True, cwd=ROOT / "tools")
try:
    piped = json.loads(run.stdout)
except ValueError:
    piped = None
check("convert --target agentspec --output - prints the component as JSON",
      run.returncode == 0 and piped == exported["config"], run.stderr[-300:])
run = subprocess.run([*adef, "import", "-", "--source", "agentspec", "--output", "-"], input=run.stdout,
                     capture_output=True, text=True, cwd=ROOT / "tools")
try:
    piped = json.loads(run.stdout)
except ValueError:
    piped = None
check("import --source agentspec reads it back to the same document",
      run.returncode == 0 and piped == invoice, run.stderr[-300:])

print("\n" + "─" * 55)
if not AgentSpecDeserializer:
    print("  pyagentspec is not installed: the checks that load exports with it were skipped")
if failures:
    print(f"  FAILED  —  {failures} of {checks} checks failed")
    sys.exit(1)
print(f"  ALL GOOD  —  {checks}/{checks} checks passed")
