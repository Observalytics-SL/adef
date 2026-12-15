# SC-006 · ADEF — Agent Definition and Exchange Format

[![Schema Commons Standard](assets/schema-commons-badge.svg)](https://github.com/Observalytics-SL) ![Draft 3.5](https://img.shields.io/badge/status-draft%203.5-orange) [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25232338.svg)](https://doi.org/10.5281/zenodo.25232338) [![Cite](https://img.shields.io/badge/cite-CITATION.cff-blue)](CITATION.cff) [![IETF I-D](https://img.shields.io/badge/IETF%20I--D-draft--schemacommons--adef--00-9cf)](https://datatracker.ietf.org/doc/draft-schemacommons-adef/) [![CI](https://github.com/Observalytics-SL/adef/actions/workflows/validate.yml/badge.svg)](https://github.com/Observalytics-SL/adef/actions/workflows/validate.yml)

> **Portable AI agent definitions.** AI agent frameworks each use a proprietary format for goals, model routing, tools, memory, and orchestration topology. ADEF is a vendor-neutral JSON Schema document format that captures all of that in a single file any conforming runtime can execute.

> ADEF was called AAIF (Autonomous Agent Interchange Format) up to version 3.4. It is unrelated to the Agentic AI Foundation, the Linux Foundation project that uses the acronym AAIF.

## The problem

An agent you build in one tool is hard to move to another. Goals, tools, memory, guardrails, provider routing, and orchestration topology are all expressed differently per vendor, so moving an agent means rewriting it.

## The solution

A single, vendor-neutral agent definition covering the full lifecycle of a production multi-agent system:

```json
{
  "agent_id": "...",
  "agent": {
    "goal": "...",
    "model": { "provider": "anthropic", "preferred": "claude-opus-5-5", "fallbacks": [...] },
    "orchestration": { "role": "orchestrator", "subagents": [...], "parallel_execution": true },
    "context": [...],
    "tools": [...],
    "memory": [...],
    "constraints": [...],
    "outcome_contracts": [...],
    "runtime": { "timeout_seconds": 300 },
    "telemetry": { "tracing": true },
    "evaluation": { "judge_model": "gpt-5.6-sol", "metrics": [...] },
    "compliance": { "safety_level": "strict", "data_residency": "EU" }
  }
}
```

Aligned with OpenAI/Anthropic/Gemini function-calling, Model Context Protocol (MCP), OpenTelemetry, and W3C PROV.

## Status & honest expectations

ADEF is an **early-stage draft standard with no external adopters yet**. "Run anywhere" is the design goal, not a claim about today — true cross-runtime portability depends on other platforms implementing it, which hasn't happened yet. It is also not the only format of its kind: [Open Agent Specification](https://github.com/oracle/agent-spec) is the closest, and [SPECIFICATION §N](SPECIFICATION.md) compares it and others with ADEF. What you can use now:

- a clean, versioned **export/import format** for your own agent library, so agents aren't trapped in one tool;
- **dogfooding** on a reference runtime (the first runtime to implement ADEF is listed as the reference in [ADOPTERS.md](ADOPTERS.md));
- **first-adopter credibility** if you help shape the spec early.

Two known design trade-offs are documented rather than hidden: routing/handoff conditions can be natural-language hints (non-deterministic — prefer the structured forms in [§V](SPECIFICATION.md)), and full **Stateful** conformance (live migration, streaming handoff) is large — most implementations should target **Enterprise** first.

## What's new in 3.5

- **Outcome verification.** An agent can finish without errors while the result it was meant to bring about never happens. Agent definitions can now declare that result in advance, with the source and method to check it (`agent.outcome_contracts[]`), and a separate record states what an independent check found: `verified`, `not_achieved` or `unable_to_confirm`. The agent's own output never counts as proof. See [SPECIFICATION §AA](SPECIFICATION.md).
- **Track record.** An outcome summary counts those records over a period: how many runs, how many verified, not achieved or unconfirmed, and how many nobody checked. Anyone with the records can recompute it ([§AD](SPECIFICATION.md)).
- **Signatures you can check.** Definitions, outcome records and summaries are signed the same way, with a key id, and `python -m adef sign` and `verify` do it ([§AC](SPECIFICATION.md)).
- **Agent Skills.** `agent.skill_refs[]` points at skills in the `SKILL.md` format ([§AE](SPECIFICATION.md)).
- **Open Agent Specification.** A two-way converter, checked against Oracle's own library.
- **New name.** AAIF is now ADEF. Existing documents stay valid, and the old identifiers work throughout 3.x ([§AB](SPECIFICATION.md)).
- **Corrections.** The comparison with other agent formats, the MCP guidance, and the status of the OpenAI Assistants converter.

Earlier versions added multi-agent topologies and provider fallbacks (2.0), vault references and capability negotiation (2.1), Agent State checkpoints and streaming handoff (3.0), platform manifests (3.1), structured conditions (3.2), and registries with self-certification (3.4). See [CHANGELOG.md](CHANGELOG.md).

## Multi-agent topology patterns

```
1. Sequential pipeline      [A] → [B] → [C] → [D]

2. Parallel swarm           [Orchestrator]─┬─[Worker A]─┐
   (fan-out / fan-in)                      ├─[Worker B]─┤─[Synthesizer]
                                           └─[Worker C]─┘

3. Dynamic routing          [Router]─when:X──→[Specialist A]
                                    ─when:Y──→[Specialist B]

4. Mid-run handoff          [Agent A]─condition──→[Agent B]
```

## LLM provider support

ADEF supports 16 providers out of the box: `openai`, `anthropic`, `google`, `vertex_ai`, `mistral`, `cohere`, `groq`, `ollama`, `azure_openai`, `bedrock`, `huggingface`, `together`, `fireworks`, `deepseek`, `xai`, `openrouter`. Anything else — GitHub Copilot, Cline-routed endpoints, self-hosted LiteLLM/vLLM gateways — uses `provider: "custom"` with `provider_id` + `base_url` (no enum churn). Set `model.routing_strategy` to `cost`, `latency`, `quality`, or `round_robin` for platform-level optimisation.

## Extensibility, tooling, and citation

- **Extend without forking.** Open extension points (providers, capabilities, condition languages, vault providers, memory backends, tool protocols) live in community [`registries/`](registries/) with IANA-style registration policies. Add an identifier by pull request; no schema version bump. The schema enums are just a *recommended subset*. See [SPECIFICATION §X](SPECIFICATION.md).
- **Verify conformance.** Self-certify per level and direction against the public test suite and publish a machine-readable report at `/.well-known/adef-conformance.json`. See [CONFORMANCE.md](CONFORMANCE.md).
- **Convert.** The reference `adef` package converts an agent to an [Open Agent Specification](https://github.com/oracle/agent-spec) `Agent` component and back. Name, instructions, model and tools use native fields; the rest travels in the other format's extension point and is restored on the way back. An Agent Spec runtime does not act on those ADEF-only parts, and flows are not converted. There are also one-way starter exporters for LangGraph, CrewAI and AutoGen, and a converter for OpenAI Assistants that is kept for saved objects only; OpenAI shut that API down on 2026-08-26.
- **Cite it.** [`CITATION.cff`](CITATION.cff), or the Zenodo DOI [10.5281/zenodo.25232338](https://doi.org/10.5281/zenodo.25232338), which covers 3.5.0 and later and resolves to the latest version. Zenodo keeps the earlier version as a separate record: 3.4.0, published under the name AAIF, is [10.5281/zenodo.20845316](https://doi.org/10.5281/zenodo.20845316).
- **Report issues safely.** [SECURITY.md](SECURITY.md) defines the threat model and disclosure process.

```bash
# validate, convert, check an outcome record
PYTHONPATH=tools python -m adef validate examples/invoice-chaser.json
PYTHONPATH=tools python -m adef convert  examples/invoice-chaser.json --target agentspec --output agent.agentspec.json
PYTHONPATH=tools python -m adef import   agent.agentspec.json --source agentspec
PYTHONPATH=tools python -m adef check-outcome examples/outcome-verified.json --definition examples/invoice-chaser.json
PYTHONPATH=tools python -m adef check-summary examples/outcome-summary.json --records examples --definition examples/invoice-chaser.json --jwks examples/keys/example-verifier.jwks.json
python tools/validate.py --all

# test suites (also run in CI)
python tools/test_conformance.py   # tests/conformance/ must-pass + must-reject corpus
python tools/test_registries.py    # registries/ ↔ schema-enum consistency
python tools/test_outcomes.py      # outcome verification rules, digests, old names
python tools/test_summaries.py     # outcome summaries and signatures
python tools/test_agentspec.py     # Open Agent Specification converter, both directions
python tools/test_roundtrip.py     # legacy OpenAI Assistants converter
```

## Use cases

| Role | Benefit |
|------|---------|
| **Platform builders** | One import/export format to map to, instead of one per framework |
| **Enterprise teams** | Enforce compliance (`data_residency`, PII handling, audit log) declaratively |
| **DevOps / MLOps** | CI/CD gates using `evaluation.test_cases[]` and LLM-as-judge scoring |
| **Developers** | Share and reuse agents from a common library with full context |
| **Open-source communities** | Build a vendor-neutral ecosystem of production-grade agents |

## Files

| File | Description |
|------|-------------|
| [SPECIFICATION.md](SPECIFICATION.md) | Full specification: terminology (RFC 2119), field dictionary, topology, conditions (§V), extension registries (§X), conformance (§Y), outcome verification (§AA), old names (§AB), references (§Z) |
| [WHITEPAPER.md](WHITEPAPER.md) | Essay on the case for a portable agent format, with a readiness assessment |
| [ABSTRACT.md](ABSTRACT.md) | Structured abstract for registry submission, IETF I-D, and citation |
| [CONFORMANCE.md](CONFORMANCE.md) | How to self-certify a platform and publish a conformance report |
| [SECURITY.md](SECURITY.md) | Threat model and vulnerability disclosure policy |
| [CITATION.cff](CITATION.cff) | Citation metadata (GitHub "Cite this repository" + Zenodo DOI) |
| [registries/](registries/) | Community extension registries (providers, capabilities, condition langs, vaults, backends, protocols) |
| [CHANGELOG.md](CHANGELOG.md) | Version history and roadmap |
| [ADOPTERS.md](ADOPTERS.md) | Self-service adopter and implementation registry |
| [schema/conformance-report.schema.json](schema/conformance-report.schema.json) | JSON Schema — platform conformance self-certification report |
| [schema/platform-manifest.schema.json](schema/platform-manifest.schema.json) | JSON Schema — platform capability manifest |
| [schema/agent.schema.json](schema/agent.schema.json) | JSON Schema (draft 2020-12) — agent definition |
| [schema/agent-state.schema.json](schema/agent-state.schema.json) | JSON Schema (draft 2020-12) — agent state checkpoint |
| [schema/outcome-verification.schema.json](schema/outcome-verification.schema.json) | JSON Schema (draft 2020-12) — outcome verification record |
| [schema/outcome-summary.schema.json](schema/outcome-summary.schema.json) | JSON Schema (draft 2020-12) — outcome summary: counts of records per verdict over a period |
| [context.jsonld](context.jsonld) | JSON-LD context mapping all ADEF terms to URIs (schema.org, PROV-O, Dublin Core, ADEF vocab) |
| [examples/invoice-chaser.json](examples/invoice-chaser.json) | Worker agent: AR automation with MCP tool, Redis + Postgres memory, EU compliance |
| [examples/research-summarizer.json](examples/research-summarizer.json) | Worker agent: web research with multi-provider fallbacks, Qdrant vector memory, evaluation |
| [examples/orchestrator-pipeline.json](examples/orchestrator-pipeline.json) | Orchestrator: sequential 4-agent BI pipeline with human-in-the-loop |
| [examples/code-review-swarm.json](examples/code-review-swarm.json) | Orchestrator: parallel 3-reviewer swarm with consensus + synthesizer |
| [examples/invoice-chaser-checkpoint.json](examples/invoice-chaser-checkpoint.json) | Agent State: Invoice Chaser mid-run checkpoint in `awaiting_approval` status |
| [examples/outcome-summary.json](examples/outcome-summary.json) | Outcome summary: the two records for one contract, counted and signed. Public key in [examples/keys/](examples/keys/) |
| `examples/outcome-*.json` | Outcome records for Invoice Chaser: [verified](examples/outcome-verified.json), [not achieved](examples/outcome-not-achieved.json), [unable to confirm](examples/outcome-unable-to-confirm.json) |
| [examples/platform-manifest.json](examples/platform-manifest.json), [examples/conformance-report.json](examples/conformance-report.json) | Platform manifest and conformance report of a fictional runtime |
| [tests/conformance/](tests/conformance/) | Normative test corpus: must-pass (`valid/`) and must-reject (`invalid/`, `invalid-semantic/`) fixtures |
| [tools/](tools/) | Reference `adef` Python package, validator, and test suites |

## Validate

```bash
python tools/validate.py --all            # the examples
python tools/validate.py my-agent.json    # your own files
```

## Quick start: importing an agent

```python
import json, jsonschema

# 1. Load an ADEF definition
with open("examples/invoice-chaser.json") as f:
    agent_def = json.load(f)

# 2. Validate against the schema
with open("schema/agent.schema.json") as f:
    jsonschema.validate(agent_def, json.load(f))

# 3. Extract what your platform needs
agent = agent_def["agent"]
primary_model   = f"{agent['model']['provider']}/{agent['model']['preferred']}"
fallback_chain  = [(f["provider"], f["model"]) for f in agent["model"].get("fallbacks", [])]
tools           = agent.get("tools", [])
constraints     = agent.get("constraints", [])
runtime_timeout = agent.get("runtime", {}).get("timeout_seconds", 120)
```

## Conformance levels

| Level | Requirements |
|-------|-------------|
| **Core** | Valid schema; `name` + `goal` present |
| **Tooled** | Core + ≥1 tool with `parameters_schema` |
| **Portable** | Tooled + `constraints[]` + resolvable endpoints |
| **Multi-agent** | Portable + `orchestration.role` + subagents or handoff |
| **Observable** | Portable + tracing enabled + ≥1 evaluation metric |
| **Enterprise** | Observable + compliance declared + audit log + signature |
| **Stateful** *(advanced)* | Enterprise + `required_capabilities[]` declared + `state.checkpoint` capability + Agent State checkpoints supported |

> **Pick a target, don't climb to the top.** Most of ADEF's value lands at **Portable → Enterprise** (all expressible in `agent.schema.json`). **Stateful** is a separate advanced tier covering v3 live state, migration, and streaming handoff — adopt it only when live pause/resume or cross-runtime migration is an actual requirement. See [SPECIFICATION §M](SPECIFICATION.md).

## Companion standards

| Standard | What it adds |
|----------|-------------|
| [ACPM — SC-014](https://github.com/Observalytics-SL/acpm) | Capability profiles: what an agent, platform, tool, or model *offers* — trust, cost, SLA, delegation |
| [AREG — SC-013](https://github.com/Observalytics-SL/areg) | Agent registry: how to publish and discover ADEF agents |

*Licensed CC BY 4.0 — part of [Schema Commons](https://github.com/Observalytics-SL).*
