# SC-006 ADEF — Abstract

**Standard:** SC-006 · **Full name:** Agent Definition and Exchange Format
**Acronym:** ADEF (formerly AAIF) · **Version:** 3.5.0 · **Status:** Public Draft
**License:** CC BY 4.0 · **Date:** December 2026
**Repository:** https://github.com/Observalytics-SL/adef
**Schema:** https://schemacommons.org/SC-006/agent.schema.json
**Namespace:** https://schemacommons.org/SC-006/vocab#

ADEF was called AAIF (Autonomous Agent Interchange Format) up to version 3.4. It is unrelated to the Agentic AI Foundation, the Linux Foundation project that uses the acronym AAIF.

---

## One-paragraph abstract (for directories, registries, and citations)

The Agent Definition and Exchange Format (ADEF, SC-006) is an open, vendor-neutral JSON Schema standard for the portable definition of AI agents. An ADEF document encapsulates an agent's identity, goal, system instructions, LLM provider preferences and fallback routing, multi-agent orchestration topology (sequential pipeline, parallel swarm, dynamic routing, mid-run handoff), tool catalogue (supporting function, MCP, HTTP, and OpenAPI protocols with structured authentication), memory configuration (including vector backends and retrieval strategies), runtime policy, OpenTelemetry telemetry settings, LLM-as-judge evaluation criteria, compliance controls (data residency, PII handling, human-in-the-loop approval), and outcome contracts that state how an independent party can check whether a run achieved its intended result. An agent defined in ADEF can be validated offline, committed to version control, and imported into any platform that implements the format. ADEF is part of Schema Commons, a family of open, CC BY 4.0 licensed data standards.

---

## Extended abstract (for conference submission, IETF I-D, or W3C Note)

### Problem

The multi-agent LLM platform ecosystem is fragmented across more than a dozen competing frameworks (LangGraph, CrewAI, AutoGen, Open WebUI, Cline, Semantic Kernel, and others), each with a proprietary agent definition format. This fragmentation prevents portability, complicates auditing, and forces organisations to re-implement agent logic when changing or combining platforms. Existing adjacent standards — the Model Context Protocol (MCP) for tool invocation and the A2A Agent Card for discovery — address specific sub-problems but do not provide a complete, portable agent definition. Other formats for portable agent definitions exist, among them Open Agent Specification (Oracle), the expired Internet-Draft Agent Definition Language, AgentSchema (Microsoft) and Agent File (Letta); none is established across vendors yet. Section N of the specification compares them with ADEF.

### Contribution

ADEF defines a portable agent definition document as a JSON Schema (draft 2020-12) object with the following normative components:

1. **Identity** — globally unique `agent_id` (UUID), `status` lifecycle, semantic versioning.
2. **LLM routing** — primary provider and model, an ordered `fallbacks[]` chain spanning 16 enumerated providers plus a `custom` escape hatch (`provider_id` + `base_url`) for gateways like OpenRouter, Copilot, or self-hosted proxies, and a platform-level `routing_strategy` (preferred\_first, cost, latency, quality, round\_robin).
3. **Orchestration** — five agent roles (orchestrator, worker, evaluator, router, synthesizer), four topology patterns (sequential pipeline, parallel swarm, dynamic routing, mid-run handoff), loop guard (`max_iterations`), and a consensus mechanism (majority\_vote, best\_of\_n, referee, first\_success).
4. **Tools** — function, MCP, HTTP, and OpenAPI tool protocols with `parameters_schema`, `output_schema`, structured authentication (bearer, api\_key, OAuth2, AWS SigV4) via environment variable references, per-tool rate limits, and cache TTLs.
5. **Memory** — four scopes (user, session, task, long\_term) across eight storage backends, with vector retrieval configuration (embedding model, retrieval strategy, top\_k).
6. **Runtime** — timeout, retry backoff, concurrency, async/batch execution modes, named work queues.
7. **Telemetry** — OpenTelemetry tracing (with OTLP endpoint), Prometheus metrics, W3C Trace Context propagation.
8. **Evaluation** — LLM-as-judge model, nine standard metric types with threshold gates, golden test cases for CI/CD regression.
9. **Compliance** — four safety levels, data residency constraints (EU/US/UK/APAC), PII handling modes, audit log requirement, human-in-the-loop approval gates.
10. **Provenance** — author, source platform, timestamps, license, inter-standard references, optional Ed25519 signature.

ADEF v2.1 adds three backwards-compatible extensions: `auth.vault_ref` (structured reference to secrets in AWS Secrets Manager, HashiCorp Vault, Azure Key Vault, GCP Secret Manager, or 1Password); `required_capabilities[]` (dot-namespaced vocabulary for capability negotiation, see §R); and `model.params.extended` (provider-specific pass-through parameters).

ADEF v3 introduces a companion schema, `agent-state.schema.json`, for portable agent state checkpoints. An Agent State document captures conversation history, memory snapshot (without embeddings), pipeline position, pending tool calls, and subagent states, enabling pause/resume, cross-platform live migration, and crash recovery. ADEF v3 also specifies a streaming handoff wire format (`application/x-adef-handoff+ndjson`) for uninterrupted mid-generation platform migration.

ADEF v3.5 adds outcome verification: `agent.outcome_contracts[]` declares intended results before a run, and `outcome-verification.schema.json` defines a separate record of what an independent check found afterwards. A definitive verdict needs evidence from a source other than the executing agent, and a check that could not settle the matter is recorded as `unable_to_confirm`, not as failure. An outcome summary counts these records over a period and carries a digest of them, so that the counts can be recomputed. Definitions, records and summaries can be signed in one format, a detached JSON Web Signature that names its key. `agent.skill_refs[]` references Agent Skills.

All fields added since v1 are optional. The minimum conformant document requires only `sc_standard: "SC-006"`, `agent.name`, and `agent.goal`, preserving backward compatibility with v1.

### Design rationale

ADEF follows four design principles: *declare, don't bind* (model and tools are preferences, not hard requirements); *safety first-class* (constraints and compliance are normative, not advisory); *composable* (references to other Schema Commons standards are first-class context); *observable by default* (telemetry is opt-out, not opt-in).

### Relationship to adjacent standards

ADEF uses MCP as one of four tool protocols and is structurally compatible with A2A Agent Cards (the identity and skills in an ADEF definition can be projected onto an Agent Card). ADEF does not replace either protocol; it sits above them as the agent's portable blueprint. ADEF's `agent-state.schema.json` (§Q) is also complementary to the IETF individual draft draft-gaikwad-aps-profile (Agent Persistent State Profile, APS): APS specifies a storage-service class for hosting agent state, while ADEF specifies the portable document captured from a running agent — the former is the volume layer, the latter is the application-level checkpoint that could be stored on it. For telemetry, ADEF defers span-attribute semantics to the OpenTelemetry GenAI semantic conventions (or, as an acceptable alternative, OpenInference) rather than defining its own — see §N and §J of the specification.

### Validation

The schema is implemented as JSON Schema 2020-12. All included examples validate in continuous integration, together with a corpus of documents that must pass and must be rejected. A Python reference validator is included in the repository.

### Status and next steps

ADEF v3.5.0 is a Public Draft. A conformance test corpus and self-certification program (§Y), a platform capability manifest (§U), extension registries (§X) and outcome verification (§AA) are included. Priority gaps before a stable release: (1) a two-way converter for a live framework or format; the current exporters for LangGraph, CrewAI and AutoGen are one-way starters, and the two-way OpenAI Assistants converter is legacy since that API was shut down in August 2026; (2) SchemaStore registration; (3) external adopters beyond the reference runtime. Community contributions are invited.

---

## Keywords

AI agents · multi-agent systems · LLM orchestration · agent portability · interoperability · JSON Schema · Model Context Protocol · OpenTelemetry · compliance · Schema Commons

---

## Citation

```bibtex
@techreport{adef-sc006-v35,
  title     = {Agent Definition and Exchange Format (ADEF) — SC-006 v3.5.0},
  author    = {van Bussel, Bob},
  year      = {2026},
  month     = {December},
  type      = {Public Draft},
  institution = {Schema Commons},
  url       = {https://github.com/Observalytics-SL/adef},
  note      = {Formerly AAIF. CC BY 4.0}
}
```

---

## Contact

- **Issues and proposals:** https://github.com/Observalytics-SL/adef/issues
- **Working group:** See CONTRIBUTING.md in the repository
- **General enquiries:** general@observalytics.com
