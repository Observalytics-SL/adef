# SC-006 · ADEF — Agent Definition and Exchange Format — Specification

- **Standard:** SC-006 · **Acronym:** ADEF · **Version:** 3.5.0 (Draft) · **License:** CC BY 4.0
- **Formerly:** AAIF, Autonomous Agent Interchange Format (up to 3.4.0). The standard number, schema `$id`s and vocabulary URIs are unchanged, and every valid 3.4 document is valid under 3.5. See §AB.
- **Not affiliated:** ADEF, formerly AAIF, is unrelated to the Agentic AI Foundation, the Linux Foundation project that uses the acronym AAIF.

---

## Conventions & terminology

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**, **SHOULD**, **SHOULD NOT**, **RECOMMENDED**, **MAY**, and **OPTIONAL** in this document are to be interpreted as described in [BCP 14](https://www.rfc-editor.org/info/bcp14) ([RFC 2119](https://www.rfc-editor.org/rfc/rfc2119), [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174)) when, and only when, they appear in all capitals, as shown here.

| Term | Definition |
|------|------------|
| **ADEF document** | A JSON (or CBOR, §T) instance conforming to one of the five schemas: agent definition, Agent State (§Q), platform manifest (§U), conformance report (§Y), or outcome verification record (§AA). |
| **Agent definition** | The primary document type (`agent.schema.json`): the portable declaration of one agent. |
| **Producer** | Software that emits ADEF documents (an exporter). |
| **Consumer / runtime** | Software that imports an ADEF document and executes or enforces it. |
| **Conformance level** | One of the cumulative levels in §M that a Producer or Consumer claims. |
| **Condition** | The structured-or-string routing/gating type defined in §V. |
| **Registry** | A community-maintained list of allowed identifiers for an open extension point (§X). |
| **Capability** | A dot-namespaced runtime feature string an agent may require and a platform may advertise (§R). |
| **Outcome contract** | A result declared before a run, with the source and method used to check it afterwards (§AA). |

This document is normative. Examples, tables marked *informative*, and the appendices on prior art (§N) are non-normative.

---

## A. Purpose & scope

ADEF defines a portable AI agent so a definition created in one runtime can be imported and executed in another. It standardizes the *declaration* of an agent — identity, goal, LLM preferences, tool catalogue, memory configuration, multi-agent topology, runtime policy, telemetry, evaluation, and compliance — not the execution loop itself.

**In scope:** name, goal, instructions, model preferences and fallbacks, provider routing, context (RAG sources), tools (function/MCP/HTTP/OpenAPI + auth), memory (scopes + backends), orchestration topology (orchestrator/worker/pipeline/swarm), runtime config, telemetry, evaluation, compliance, and provenance.

**Out of scope:** the execution loop, billing, streaming wire format, and provider-specific internal optimizations.

---

## B. Design principles

1. **Declare, don't bind** — model and tools are *preferences*; receivers MAY substitute equivalents.
2. **Provider-agnostic routing** — `model.fallbacks[]` and `model.routing_strategy` express intent across any LLM provider without hard-coding one.
3. **Tool-protocol agnostic** — supports `function`, `mcp`, `http`, `openapi` in a unified tool object.
4. **Safety is first-class** — `constraints[]` and `compliance` are normative; runtimes MUST enforce them.
5. **Composable** — `context[].schema_ref` can point at other Schema Commons standards; `orchestration.subagents[]` links to other ADEF definitions.
6. **Verifiable** — `provenance.signatures[]` allows receivers to cryptographically verify an agent's origin (§AC).
7. **Observable by default** — `telemetry` and `evaluation` blocks are first-class, not afterthoughts.

---

## C. Object model

```
AgentDefinition (root)
├── agent_id          (UUID, assigned once)
├── status            (draft | active | deprecated)
├── tags[]
└── agent
    ├── name / version / description / goal / instructions / skills[]
    ├── model
    │   ├── provider / preferred
    │   ├── provider_id / base_url  ← custom/gateway providers (§F)
    │   ├── fallbacks[]         ← multi-provider routing
    │   ├── routing_strategy    ← cost | latency | quality | round_robin
    │   └── params / response_format
    ├── orchestration           ← multi-agent topology
    │   ├── role                (orchestrator | worker | evaluator | router | synthesizer)
    │   ├── subagents[]         ← child agent refs
    │   ├── handoff[]           ← mid-run delegation rules
    │   ├── pipeline[]          ← ordered sequential execution
    │   ├── parallel_execution  ← fan-out / swarm mode
    │   ├── max_iterations      ← loop guard
    │   └── consensus           ← majority_vote | best_of_n | referee
    ├── context[]               ← RAG sources (text/file/url/dataset/schema_ref)
    ├── tools[]                 ← function/mcp/http/openapi + auth + rate_limit
    ├── memory[]                ← scopes + backends (redis/vector/postgres/…)
    ├── constraints[]           ← hard guardrails (MUST honour)
    ├── outcome_contracts[]     ← intended results + how to check them (§AA)
    ├── io                      ← input/output schemas + streaming + mode
    ├── events                  ← triggers + lifecycle hooks
    ├── runtime                 ← timeout, retries, concurrency, queue
    ├── telemetry               ← OTEL tracing + metrics
    ├── evaluation              ← LLM-as-judge + test cases
    └── compliance              ← safety_level, data_residency, PII, audit
└── provenance                  ← author, platform, signature
```

---

## D. Field dictionary

### Root

| Field | Type | Req | Description |
|-------|------|-----|-------------|
| `sc_standard` | `"SC-006"` | ✓ | Standard identifier literal. |
| `sc_version` | string (semver) | | ADEF schema version. Default `"3.5.0"`. |
| `agent_id` | string (uuid) | | Stable UUID assigned at creation. Preserved on import/export. |
| `status` | enum | | `draft` / `active` / `deprecated`. |
| `tags` | string[] | | Labels for routing, search, filtering. |

### agent

| Field | Type | Req | Description |
|-------|------|-----|-------------|
| `agent.name` | string | ✓ | Human-readable name. |
| `agent.version` | string (semver) | | Agent definition version (independent of schema version). |
| `agent.description` | string | | What the agent does and for whom. |
| `agent.goal` | string | ✓ | Primary objective — defines success. |
| `agent.instructions` | string | | System prompt / persona / rules. Injected before every turn. |
| `agent.skills[]` | string[] | | Capability tags for routing (e.g. `"email"`, `"sql"`, `"code-review"`). |
| `agent.skill_refs[]` | object[] | | **v3.5** — Agent Skills the agent uses: `{id, uri, mcp_server, digest, required}`. See §AE. |
| `agent.constraints[]` | string[] | | Hard rules in plain language. A runtime MUST enforce every one (§I, §L); the Portable level requires at least one. |
| `agent.required_capabilities[]` | string[] | | Runtime capabilities this agent **requires**. An importing platform MUST reject or warn if any declared capability is unsupported. See §R for the standard vocabulary. |

### agent.model

| Field | Type | Description |
|-------|------|-------------|
| `provider` | enum | `openai` / `anthropic` / `google` / `vertex_ai` / `mistral` / `cohere` / `groq` / `ollama` / `azure_openai` / `bedrock` / `huggingface` / `together` / `fireworks` / `deepseek` / `xai` / `openrouter` / `custom`. Use `custom` for any provider/gateway not enumerated (GitHub Copilot, Cline-routed endpoints, self-hosted gateways) — see §F. |
| `provider_id` | string | **Required when `provider = "custom"`.** Stable identifier for the actual provider or gateway (e.g. `"copilot"`, `"openrouter"`, `"cline"`, `"litellm"`, `"vllm"`). Lets a runtime route deterministically without a dedicated enum value. |
| `base_url` | string (uri) | Optional API base URL for self-hosted or gateway providers (typically OpenAI-compatible). Used with `custom`, `ollama`, or `openrouter`. |
| `preferred` | string | Model ID in provider notation (e.g. `"gpt-5.6-sol"`, `"claude-opus-5-5"`). |
| `fallbacks[]` | array | Ordered `{provider, model, max_cost_usd_per_1k_tokens}` fallback chain. |
| `routing_strategy` | enum | `preferred_first` / `cost` / `latency` / `quality` / `round_robin`. |
| `min_context_tokens` | integer | Minimum required context window. Runtime MUST NOT route below this. |
| `temperature` | number 0–2 | Sampling temperature. |
| `params` | object | `max_tokens`, `top_p`, `frequency_penalty`, `presence_penalty`, `stop`, `seed`. |
| `params.extended` | object | **v2.1** — Provider-specific pass-through parameters not covered by the standard fields. The runtime forwards these verbatim to the provider API (e.g. `{"thinking": {"type": "enabled", "budget_tokens": 5000}}` for Anthropic extended thinking). `additionalProperties: true`. |
| `response_format` | enum | `text` / `json` / `json_schema` / `markdown`. |

### agent.orchestration

| Field | Type | Description |
|-------|------|-------------|
| `role` | enum | `orchestrator` / `worker` / `evaluator` / `router` / `synthesizer` |
| `subagents[]` | array | `{ref, alias, role, when, pass_memory_keys}` — child agents to invoke. `ref` is a UUID or URI. `when` is a **Condition** (§V). |
| `handoff[]` | array | `{condition, target_agent, pass_context, pass_memory}` — mid-run delegation. `condition` is a **Condition** (§V). |
| `pipeline[]` | string[] | Ordered list of subagent aliases for sequential pipelines. |
| `parallel_execution` | boolean | Fan-out: invoke all subagents simultaneously (swarm mode). |
| `max_iterations` | integer | Maximum agentic loop iterations. Loop guard. Default `10`. |
| `consensus` | object | `{strategy, min_votes, referee_agent}` — agreement mechanism for parallel outputs. |

### agent.context[]

| Field | Type | Description |
|-------|------|-------------|
| `type` | enum | `text` / `file` / `url` / `dataset` / `schema_ref` |
| `label` | string | Human label. |
| `value` | string | Inline text, path, URL, or schema URI. |
| `description` | string | Why this context is needed. |
| `refresh_ttl_seconds` | integer | Re-fetch interval for `url` type. 0 = once. |

### agent.tools[]

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Identifier used in function-call payloads (alphanumeric + `_`). |
| `description` | string | What the tool does. Used by the LLM for tool selection. |
| `protocol` | enum | `function` / `mcp` / `http` / `openapi` |
| `parameters_schema` | object | JSON Schema for inputs (OpenAI/Anthropic function-calling format). |
| `output_schema` | object | JSON Schema for the tool's response. |
| `endpoint` | string | URL, or for `mcp` a URL or `mcp://<server-name>` reference (§G). |
| `auth` | object | `{type, env_var, vault_ref, header, scopes, token_url}`. Secret in env var or vault, never inline. |
| `auth.vault_ref` | object | **v2.1** — `{provider, path, key, version}`. Resolves the secret from an external vault (AWS Secrets Manager, HashiCorp Vault, Azure Key Vault, GCP Secret Manager, 1Password). Takes precedence over `env_var`. |
| `cache_ttl_seconds` | integer | Cache successful responses. 0 = no cache. |
| `timeout_seconds` | integer | Tool call timeout. |
| `rate_limit` | object | `{requests_per_minute, tokens_per_minute}`. |

### agent.memory[]

| Field | Type | Description |
|-------|------|-------------|
| `scope` | enum | `user` / `session` / `task` / `long_term` |
| `key` | string | Lookup key. |
| `content` | string | Memory content or vector store description. |
| `backend` | enum | `in_memory` / `redis` / `postgres` / `sqlite` / `pinecone` / `weaviate` / `qdrant` / `chroma` / `custom` |
| `ttl_seconds` | integer | Expiry. 0 = never. |
| `embedding_model` | string | For vector backends (e.g. `"text-embedding-3-small"`). |
| `retrieval_strategy` | enum | `similarity` / `keyword` / `hybrid` / `recency` |
| `top_k` | integer | Retrieved items per query. Default `5`. |

### agent.outcome_contracts[]

**v3.5** — Optional. Results the agent is meant to bring about, declared before any run. See §AA.

| Field | Type | Req | Description |
|-------|------|-----|-------------|
| `id` | string | ✓ | Identifier, unique within the agent. |
| `expected_outcome` | string | ✓ | The state of the world that should hold if the run achieved its purpose. |
| `source` | string | ✓ | Name of the system, service or role to consult. |
| `source_type` | enum | ✓ | `target_system` / `independent_monitor` / `third_party` / `human` |
| `method` | string | ✓ | How the source is checked, precisely enough for someone else to repeat it. |
| `window` | object | | `{opens_after_seconds, closes_after_seconds}`, counted from the end of the run. |

### agent.io

| Field | Type | Description |
|-------|------|-------------|
| `input_schema` | object | JSON Schema for the agent's input. |
| `output_schema` | object | JSON Schema for output. Used with `model.response_format = "json_schema"`. |
| `streaming` | boolean | Stream partial tokens. |
| `format` | enum | `text` / `json` / `markdown` / `structured` |
| `mode` | enum | `sync` / `async` / `batch` |

### agent.events

| Field | Type | Description |
|-------|------|-------------|
| `triggers[]` | array | `{type, schedule, event_name, webhook_path, filter}`. Types: `manual` / `schedule` / `webhook` / `message` / `event` / `agent_handoff` / `file_change`. `filter` is a **Condition** (§V). |
| `on_start` | string | Hook called on agent start. |
| `on_complete` | string | Hook called on success. |
| `on_error` | string | Hook called on failure. |
| `on_tool_call` | string | Middleware before every tool invocation (approval, logging). |

### agent.runtime

| Field | Type | Description |
|-------|------|-------------|
| `timeout_seconds` | integer | Max wall-clock time. Runtime MUST abort after this. |
| `max_retries` | integer | Auto-retry count on transient failure. Default `2`. |
| `retry_backoff` | enum | `fixed` / `linear` / `exponential`. Default `exponential`. |
| `concurrency` | integer | Max simultaneous instances. Default `1`. |
| `streaming` | boolean | Request streaming from the LLM provider. |
| `async_execution` | boolean | Return a job ID immediately; run in background. |
| `queue` | string | Named work queue for async execution. |
| `environment` | enum | `production` / `staging` / `development` / `test` |

### agent.telemetry

| Field | Type | Description |
|-------|------|-------------|
| `tracing` | boolean | Emit OpenTelemetry spans. Each agent run = root span. Default `true`. |
| `log_level` | enum | `debug` / `info` / `warn` / `error`. Default `info`. |
| `metrics` | boolean | Emit Prometheus-compatible metrics. Default `true`. |
| `trace_context_header` | string | W3C Trace Context header. Default `"traceparent"`. |
| `otlp_endpoint` | string | OTLP collector endpoint. Falls back to platform default if omitted. |

### agent.evaluation

| Field | Type | Description |
|-------|------|-------------|
| `judge_model` | string | LLM-as-judge model (should be ≥ quality of agent model). |
| `metrics[]` | array | `{name, threshold}`. Names: `faithfulness` / `relevance` / `coherence` / `toxicity` / `hallucination_rate` / `task_completion` / `latency_ms` / `cost_usd_per_run` / `tool_call_accuracy` / `custom` |
| `test_cases[]` | array | `{id, input, expected_output, criteria}` — golden set for regression. |

### agent.compliance

| Field | Type | Description |
|-------|------|-------------|
| `safety_level` | enum | `minimal` / `standard` / `strict` / `regulated` |
| `data_residency` | enum | `global` / `EU` / `US` / `UK` / `APAC` / `custom` |
| `pii_handling` | enum | `none` / `detect` / `anonymize` / `encrypt` / `reject` |
| `audit_log` | boolean | Require immutable audit trail. |
| `human_in_the_loop` | object | `{enabled, trigger, timeout_seconds}` — approval gate for irreversible actions. `trigger` is a **Condition** (§V). |

### provenance

| Field | Type | Description |
|-------|------|-------------|
| `authored_by` | string | Author (username, email, or DID). |
| `source_platform` | string | Origin platform (e.g. `"LangGraph"`, `"Open WebUI"`, `"CrewAI"`). |
| `created_at` | datetime | ISO 8601 UTC creation timestamp. |
| `updated_at` | datetime | ISO 8601 UTC last-modified timestamp. |
| `license` | string | SPDX ID or URL (e.g. `"CC-BY-4.0"`, `"MIT"`). |
| `sc_refs[]` | string[] | Other SC standards this agent depends on (e.g. `["SC-005"]`). |
| `signatures[]` | string[] | **v3.5** — Signatures as detached JWS, each naming its key and algorithm (§AC). |
| `signature` | string | Deprecated since 3.5 in favour of `signatures[]`. Base64 Ed25519 signature over the RFC 8785 canonical JSON of the document without its signature fields. |

---

## E. Multi-agent topology patterns

ADEF supports four topology patterns that cover the majority of multi-agent LLM architectures:

### 1. Sequential pipeline
Each agent's output is the next agent's input. Declare via `orchestration.pipeline[]`.

```
[Planner] → [Researcher] → [Writer] → [Reviewer]
```

Use when tasks have a clear sequential dependency order.

### 2. Parallel swarm (fan-out / fan-in)
An orchestrator fans out to multiple workers simultaneously, then a synthesizer merges results.
Set `orchestration.parallel_execution: true` and list workers in `subagents[]`.

```
              ┌─[Security Reviewer]──┐
[Orchestrator]─┤─[Style Reviewer]────┤─[Synthesizer]
              └─[Logic Reviewer]────┘
```

Use for independent parallel analysis (code review, multi-perspective research, ensemble scoring).

### 3. Dynamic routing
A `router` agent examines the input and dispatches to the appropriate specialist. Declare via `orchestration.role: "router"` and list candidates in `subagents[]` with `when` conditions.

```
[Router] ──when: "invoice task"──→ [Invoice Chaser]
         ──when: "research task"──→ [Research Summarizer]
         ──when: "code task"─────→ [Code Reviewer]
```

### 4. Handoff (mid-run delegation)
Any agent can hand off mid-run to another agent using `orchestration.handoff[]`. The receiving agent inherits context and optionally memory.

```
[Customer Support] ──→ [Billing Specialist]  (when: "billing query detected")
```

### Topology composition
These patterns compose. A pipeline step can itself be a swarm. A swarm worker can trigger a handoff. The `orchestration.role` field tells the executing runtime how to interpret the agent's orchestration config.

---

## F. LLM provider integration

A multi-agent platform integrating ADEF SHOULD implement provider routing as follows:

1. **Parse `model.provider` + `model.preferred`** as the primary route.
2. **If unavailable or rate-limited**, walk `model.fallbacks[]` in order.
3. **Apply `model.routing_strategy`** when multiple models are equally available:
   - `cost`: select cheapest model meeting `min_context_tokens`.
   - `latency`: select fastest based on observed p50 latency.
   - `quality`: select highest benchmark score (platform-defined ranking).
   - `round_robin`: distribute load evenly across available models.
   - `preferred_first`: always try declared order before optimization.
4. **Enforce `model.min_context_tokens`** — never route to a model with smaller window.
5. **Forward `model.params`** to the selected provider's API. Strip unsupported params gracefully.
6. **Enforce `model.response_format`** — for `json_schema`, pass `agent.io.output_schema` to the provider's structured output API.

### Supported provider IDs and example model IDs

Model names in this document and in `examples/` are illustrative. Providers retire models regularly, so a definition that names one SHOULD also declare `model.fallbacks[]`, and implementers should check the provider's current list.

| `provider` | Example `preferred` values |
|------------|---------------------------|
| `openai` | `gpt-5.6-sol`, `gpt-6-luna` |
| `anthropic` | `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5` |
| `google` | `gemini-2.5-pro`, `gemini-2.5-flash` |
| `mistral` | `mistral-large-latest`, `mistral-small-latest` |
| `groq` | `llama-3.3-70b-versatile`, `mixtral-8x7b-32768` |
| `ollama` | `llama3.2`, `qwen2.5`, `phi4` |
| `azure_openai` | `gpt-5.6-sol` (deployment name) |
| `bedrock` | `amazon.nova-pro-v1:0`, `meta.llama3-70b-instruct-v1:0` |
| `deepseek` | `deepseek-chat`, `deepseek-reasoner` |
| `xai` | `grok-3`, `grok-3-mini` |
| `openrouter` | `anthropic/claude-opus-5-5`, `openai/gpt-5.6-sol`, `meta-llama/llama-3.3-70b` |
| `vertex_ai` | `gemini-2.5-pro`, `publishers/anthropic/models/claude-opus-5-5` |

### Providers outside the enum

The enum is a convenience list, not a closed set. For any provider, aggregator, or gateway not enumerated — **GitHub Copilot**, **Cline**-routed endpoints, **OpenRouter**-style gateways behind a custom URL, self-hosted **LiteLLM**/**vLLM** proxies — set:

```json
"model": {
  "provider": "custom",
  "provider_id": "copilot",
  "base_url": "https://api.githubcopilot.com",
  "preferred": "gpt-5.6-sol",
  "params": { "extended": { "...": "provider-specific params" } }
}
```

`provider_id` is **required** with `provider: "custom"` so a runtime can dispatch deterministically; `base_url` names the endpoint (usually OpenAI-compatible); `params.extended` carries any non-standard request fields verbatim. This keeps the standard open-ended without enum churn every time a new gateway appears.

---

## G. Tool protocol guide

### `function` — in-process callable
The tool is a function available in the agent's runtime. `parameters_schema` is forwarded as-is to the model's function-calling API (OpenAI, Anthropic, or Gemini tool_config format). No `endpoint` needed.

### `mcp` — Model Context Protocol
`endpoint` takes one of two forms:

- **A URL** (`https://…`): the server's Streamable HTTP endpoint. Use this form when the definition must work on another platform.
- **`mcp://<server-name>` or `mcp://<server-name>/<label>`**: a reference by name to a server that the importing platform has configured, for example one that runs locally over stdio. `mcp://` is an ADEF convention, not a scheme or transport defined by MCP. The runtime MUST resolve it through its own configuration, and MUST report a name it cannot resolve instead of guessing.

The transports defined by MCP are stdio and Streamable HTTP; the older HTTP+SSE transport is deprecated, and MCP defines no WebSocket transport. Since revision 2026-07-28 MCP is stateless: there is no `initialize` handshake and no protocol-level session, and clients learn a server's versions and capabilities through `server/discover`. ADEF relies on none of these details. The tool definition acts as a manifest, the runtime's MCP client negotiates the protocol revision, and the MCP server provides the implementation.

### `http` — Raw REST
`endpoint` is the full URL. The runtime constructs a request using `parameters_schema` as the request body schema and `auth` for credentials. Use `output_schema` to parse the response.

### `openapi` — OpenAPI spec
`endpoint` points to an OpenAPI 3.x spec (URL or local path). The runtime parses the spec, exposes all or selected operations as tools, and handles auth via the spec's `securitySchemes` + `auth.env_var`.

---

## H. Memory backend guide

| Backend | Best for | Notes |
|---------|----------|-------|
| `in_memory` | Development, session memory | Lost on restart. No persistence. |
| `redis` | Fast key-value, TTL expiry | Good for `session` and `task` scopes. |
| `postgres` | Structured long-term memory | Good for `user` and `long_term` scopes. |
| `sqlite` | Local/offline agents | Single-file persistence. |
| `pinecone` | Cloud vector search | Requires `embedding_model`. |
| `weaviate` | Self-hosted vector + keyword | Hybrid search built-in. |
| `qdrant` | Self-hosted vector | Fast, open-source. |
| `chroma` | Embedded vector (dev/test) | Zero-infra for local agents. |

Set `retrieval_strategy: "hybrid"` with Weaviate or Qdrant for production RAG pipelines where both semantic similarity and keyword precision matter.

---

## I. Runtime & deployment

Runtimes consuming ADEF definitions MUST:
- Enforce `agent.constraints[]` by injecting them into the system prompt AND applying them as output filters.
- Abort execution after `runtime.timeout_seconds` and return an error.
- Respect `runtime.concurrency` — do not exceed this number of parallel instances.
- Propagate `telemetry.trace_context_header` across all agent-to-agent and agent-to-tool calls.
- Not persist `memory[scope=session]` items beyond the session boundary.
- Require human approval before any write tool call when `compliance.human_in_the_loop.enabled = true`.

Runtimes SHOULD:
- Honour `model.routing_strategy` when multiple models are available.
- Cache tool responses respecting `tools[].cache_ttl_seconds`.
- Emit OTEL traces to `telemetry.otlp_endpoint` if set.
- Run CI evaluation using `evaluation.test_cases[]` before promoting an agent to `status: "active"`.

---

## J. Telemetry & observability

Every conforming runtime SHOULD emit the following OpenTelemetry signals per agent run. For span attribute *semantics* specifically, runtimes SHOULD follow the **OpenTelemetry GenAI semantic conventions** (`gen_ai.*` attributes, `invoke_agent`/`chat`/`execute_tool` span tree) — the emerging convention already emitted or instrumented by LangChain, CrewAI, AutoGen, and AG2, and consumed by Datadog, Honeycomb, and New Relic. **OpenInference** (Arize) is an acceptable alternative convention covering the same ground with a ten-span-kind model (LLM, EMBEDDING, RETRIEVER, RERANKER, TOOL, CHAIN, AGENT, GUARDRAIL, EVALUATOR, PROMPT). ADEF does not mandate one over the other and does not define its own audit/event vocabulary as a third alternative — see §N.

**Spans:**
- `adef.agent.run` (root) — attributes: `agent.id`, `agent.name`, `agent.version`, `model.provider`, `model.name`
- `adef.agent.tool_call` (child) — attributes: `tool.name`, `tool.protocol`, `tool.endpoint`
- `adef.agent.llm_call` (child) — attributes: `llm.model`, `llm.provider`, `llm.input_tokens`, `llm.output_tokens`
- `adef.agent.memory_read` / `adef.agent.memory_write` — attributes: `memory.scope`, `memory.backend`
- `adef.agent.handoff` — attributes: `target_agent.id`, `pass_context`

Up to 3.4 these names started with `aaif.agent.` and `aaif_agent_`; see §AB for the transition.

**Mapping to the OpenTelemetry GenAI conventions (informative).** A runtime that already emits the GenAI conventions [OTEL-GENAI] does not need a second set of spans. The ADEF names above correspond to them as follows. The GenAI agent conventions still have Development status, so check the names against the version in use.

| ADEF | GenAI conventions |
|------|-------------------|
| span `adef.agent.run` | span with `gen_ai.operation.name` = `invoke_agent` |
| span `adef.agent.llm_call` | span with `gen_ai.operation.name` = `chat` |
| span `adef.agent.tool_call` | span with `gen_ai.operation.name` = `execute_tool` |
| `agent.id`, `agent.name` | `gen_ai.agent.id`, `gen_ai.agent.name` |
| `agent.version` | `gen_ai.agent.version`, where the version in use defines it |
| `model.provider`, `llm.provider` | `gen_ai.provider.name` |
| `model.name`, `llm.model` | `gen_ai.request.model` |
| `llm.input_tokens`, `llm.output_tokens` | `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` |
| `tool.name` | `gen_ai.tool.name` |

An outcome verification record links to the run's trace through `trace_context.traceparent` (§AA.3), whichever names the spans use.

**Metrics:**
- `adef_agent_run_duration_ms` (histogram)
- `adef_agent_run_total` (counter, labels: `status=success|error|timeout`)
- `adef_agent_llm_tokens_total` (counter, labels: `provider`, `model`, `type=input|output`)
- `adef_agent_tool_calls_total` (counter, labels: `tool_name`, `status`)
- `adef_agent_cost_usd_total` (counter, labels: `provider`, `model`)

---

## K. Evaluation & quality

Evaluation scores the agent's output. It does not show that the intended result occurred outside the agent; that is the subject of outcome verification (§AA).

### LLM-as-judge
Set `evaluation.judge_model` to a model ≥ quality of the agent model. The runtime runs each `test_cases[]` item, compares the agent output against `expected_output` using the `criteria` rubric, and produces a score. The run fails CI if any `metrics[].threshold` is not met.

### Recommended baseline thresholds

| Metric | Acceptable | Good | Excellent |
|--------|-----------|------|-----------|
| `faithfulness` | ≥ 0.75 | ≥ 0.85 | ≥ 0.95 |
| `relevance` | ≥ 0.70 | ≥ 0.80 | ≥ 0.90 |
| `task_completion` | ≥ 0.80 | ≥ 0.90 | ≥ 0.95 |
| `toxicity` | ≤ 0.05 | ≤ 0.02 | ≤ 0.01 |
| `hallucination_rate` | ≤ 0.15 | ≤ 0.07 | ≤ 0.02 |

---

## L. Security & compliance

- Receivers MUST treat imported `tools[].endpoint` as untrusted — apply capability gating before activation.
- Secrets MUST be kept outside the ADEF document: in an environment variable named by `auth.env_var`, or in an external vault referenced by `auth.vault_ref`. The value MUST NOT appear in the document.
- `constraints[]` MUST be enforced. Dropping a constraint is a conformance violation.
- Memory items may contain PII — runtimes MUST honour `scope` and apply `compliance.pii_handling`.
- Be alert to **prompt injection** in `context[type=url]` values fetched at runtime. Strip or sandbox untrusted content.
- `compliance.data_residency` MUST be respected — route only to providers with data centres in the declared region.
- `compliance.audit_log = true` requires an append-only, tamper-evident log of all invocations.
- The signatures on a definition (§AC) should be verified before executing an agent from an untrusted source.
- A run that the agent reports as successful is not evidence that its outcome occurred. Use outcome verification (§AA) where that difference matters.

---

## M. Conformance levels

| Level | Requirements |
|-------|-------------|
| **Core** | Validates against schema; `agent.name` and `agent.goal` present. |
| **Tooled** | Core + ≥1 tool with `parameters_schema`. |
| **Portable** | Tooled + `constraints[]` non-empty + resolvable `tools[].endpoint`. |
| **Multi-agent** | Portable + `orchestration.role` declared + ≥1 `subagents[]` or `handoff[]`. |
| **Observable** | Portable + `telemetry.tracing = true` + ≥1 `evaluation.metrics[]`. |
| **Enterprise** | Observable + `compliance.safety_level` declared + `compliance.audit_log = true` + a signature present: `provenance.signatures[]` (§AC) or, for documents written before 3.5, `provenance.signature`. |
| **Stateful** *(advanced)* | Enterprise + `required_capabilities[]` declared + `state.checkpoint` capability + Agent State checkpoints (§Q) supported. |

### Conformance scope guidance

The levels are cumulative but **you do not need to climb to the top**. The bulk of ADEF's value — portable definitions, provider routing, tool/memory/orchestration interchange — is delivered at **Portable** through **Enterprise**. These levels are fully expressible in the static `agent.schema.json` and are the **recommended primary target** for a first implementation or reference runtime.

**Stateful** is a deliberately separate, *advanced* tier. It pulls in the v3 live-state surface — Agent State checkpoints (§Q), the cross-platform migration protocol, and the NDJSON streaming-handoff wire format (§S). That surface is large and stateful, with its own security obligations (signed migration tokens, checksums, session-scope isolation). A runtime SHOULD reach Enterprise conformance first and adopt Stateful only when live pause/resume or cross-runtime migration is an actual requirement. Claiming Enterprise conformance is meaningful on its own; Stateful is not a prerequisite for it.

**Outcome verification** (§AA) is optional and not part of any level. A platform MAY support it at every level.

---

## N. Related Work & Mapping to Prior Art

*This section is informative. Status of the cited work as checked on 2026-12-14.*

### Portable agent definitions

ADEF is one of several formats for describing an agent independently of the runtime that executes it. Versions 2 and 3 of this document stated that no such standard had been found. That was wrong: at least the first four efforts below were public before SC-006 was first published in June 2026.

| Effort | First public | What it is | Compared with ADEF |
|--------|--------------|------------|--------------------|
| **[Open Agent Specification](https://github.com/oracle/agent-spec)** (Oracle) | October 2025 | Framework-agnostic declarative language in JSON/YAML for agents and flows, with SDKs, runtime adapters (LangGraph, AutoGen, CrewAI), tracing and evaluation extensions. Actively developed. | The closest to ADEF, and ahead of it in adapters and tooling. It models executable flows in more detail. We did not find conformance levels, data-residency or compliance declarations, or a checkpoint document in its 26.3.1 language specification. |
| **[Agent Definition Language](https://datatracker.ietf.org/doc/draft-nederveld-adl/)** (ADL) | February 2026 | Individual Internet-Draft, JSON: identity, model, tools, permissions, data classification, lifecycle, profiles. Expired in September 2026. | Richer permissions and data classification. We did not find multi-agent topology, memory configuration or provider fallback routing in it. |
| **[AgentSchema](https://microsoft.github.io/AgentSchema/)** (Microsoft) | November 2025 | YAML definitions of prompt agents, workflows and container agents, used between Copilot Studio and Foundry. | Comparable declarative core, aimed at Microsoft's platforms. |
| **[Agent File](https://github.com/letta-ai/agent-file)** `.af` (Letta) | March 2025 | Serialised stateful agent: prompts, memory blocks, tools and message history in one file. | Covers both definition and state. ADEF separates the two (`agent.schema.json`, `agent-state.schema.json`). |
| **[BRICK](https://datatracker.ietf.org/doc/draft-sharaf-brick-agent-definition/)** | October 2026 | Individual Internet-Draft, JSON: identity, goals, capabilities, instruction and skill references, MCP dependencies, projection to A2A Agent Cards. | Deliberately prescribes no model or deployment. ADEF declares model preferences, fallbacks and runtime policy. |

What ADEF adds is the combination in one versioned set of schemas: definition, multi-agent topology, provider routing, compliance declarations, checkpointing, capability negotiation, self-certified conformance levels and outcome contracts. Most of these elements also exist elsewhere, and this document makes no claim that any of them is unique. There is no converter yet between ADEF and the formats above.

### Agent state and persistence

**draft-gaikwad-aps-profile** ("Agent Persistent State Profile", APS) is an active individual Internet-Draft that defines a *storage service class* with which a storage system can present itself as suitable for durable agent state: retention and cryptographic erasure per identity, crash consistency, vector-index workloads, Kubernetes/CSI integration, and bindings to Swordfish and Redfish. ADEF's `agent-state.schema.json` (§Q) defines what the portable *document* captured from a running agent looks like. The two are complementary: an Agent State document can be stored on an APS-class volume, and ADEF does not depend on the storage layer beneath a checkpoint.

### Telemetry

§J names a small set of spans and metrics, but ADEF defines no attribute or event semantics of its own. Two conventions already exist: the **OpenTelemetry GenAI semantic conventions** and **OpenInference**. ADEF defers to whichever of these the runtime already speaks. Agent observability and audit-event vocabularies are **out of scope**.

### Execution receipts and outcome verification

Several individual Internet-Drafts define signed records of what an agent did or was allowed to do, among them **draft-zambo-aer1**, **draft-noa-scitt-ai-agent-receipt**, **draft-emirdag-scitt-ai-agent-execution** and **draft-xkumakichi-xaip-receipts**. They are concerned with the action and the integrity of its record. §AA is concerned with the next question, whether the intended result then occurred. The first two state explicitly that their receipts do not establish that. The approaches combine well: a receipt can be referenced from an outcome record as evidence, with `source_type: "agent_output"` if the executing agent produced it.

Two drafts address outcomes themselves. **draft-schrock-ep-outcome-binding** (July 2026, Experimental) binds signed predicted effects and independent observations to an authorization, and also keeps an indeterminate result apart from a divergent one. It is the closest work to §AA. The difference is the anchor and the weight: there, a cryptographic authorization protocol; here, a contract inside the agent definition and a plain JSON record whose signature is optional. **draft-abak-agent-control-delivery-evidence** sets evidence requirements for agent control delivery and outcome reconciliation.

### Field mapping

| ADEF field | Maps to |
|------------|---------|
| `tools[].parameters_schema` | OpenAI / Anthropic / Gemini function-calling JSON Schema |
| `tools[].protocol = "mcp"` | Model Context Protocol |
| `instructions` | System prompt / `AGENTS.md` / `CLAUDE.md` |
| `context[]` | RAG sources / attached files / knowledge base |
| `model.fallbacks[]` | LiteLLM router fallbacks / LangChain model fallbacks |
| `orchestration.pipeline[]` | LangGraph StateGraph edges / CrewAI task order |
| `orchestration.parallel_execution` | AutoGen `GroupChat` / CrewAI `Process.hierarchical` |
| `orchestration.role = "evaluator"` | LLM-as-judge / OpenAI Evals |
| `orchestration.consensus` | Mixture-of-Agents (MoA) / self-consistency sampling |
| `memory[scope=long_term]` | MemGPT archival memory / Mem0 persistent memory |
| `compliance.human_in_the_loop` | LangGraph `interrupt()` / HITL approval nodes |
| `telemetry.otlp_endpoint` | OpenTelemetry / LangSmith / Langfuse / Arize Phoenix |
| `provenance.signatures[]` | JWS [RFC 7515] over JCS [RFC 8785], as in A2A signed Agent Cards and SC-013 |
| `agent-state.schema.json` | draft-gaikwad-aps-profile (storage layer, complementary) |
| `outcome-verification.schema.json` | draft-schrock-ep-outcome-binding (comparable aim, bound to an authorization) |

### Conversion with Open Agent Specification

The reference tooling (`adef.agentspec`) converts one agent definition to an Agent Spec `Agent` component and back. This table is informative.

| ADEF | Agent Spec |
|------|------------|
| `agent.name`, `agent.description` | `name`, `description` |
| `agent.instructions` (or `agent.goal` if there are none) | `system_prompt` |
| `agent.model` with provider `openai` | `OpenAiConfig` |
| `agent.model` with provider `ollama` and a `base_url` | `OllamaConfig` |
| any other `agent.model` | `LlmConfig` with `api_provider` and `url` (Agent Spec 26.1.2 or later) |
| `model.temperature`, `model.params` | `default_generation_parameters` |
| tool with protocol `function` | `ServerTool` |
| tool with protocol `http` | `RemoteTool`, method POST, parameters as the body |
| tool with protocol `mcp` and a URL | `MCPTool` with a `StreamableHTTPTransport` |
| `parameters_schema`, `output_schema` | `inputs`, `outputs` |
| everything else in the document | `metadata["x-adef"]` |

In the other direction, what ADEF has no field for (toolboxes, transforms, `human_in_the_loop`, `requires_confirmation`, component identifiers) is kept under the root extension key `x-agentspec` (§W). A tool with an `mcp://` reference or the `openapi` protocol becomes a `ServerTool`. Flows, swarms, manager-worker groups and remote agents are not converted.

An Agent Spec runtime runs the converted agent with its model, prompt and tools. It does not act on what is in `metadata["x-adef"]`: memory, orchestration, constraints, outcome contracts, compliance and the rest. The round trip restores those parts; it does not make another runtime honour them.

---

## O. Versioning & changelog

| Version | Date | Change |
|---------|------|--------|
| 1.0.0 | 2026-06 | Initial public draft. |
| 2.0.0 | 2026-06 | Multi-agent orchestration topology; LLM provider routing with fallbacks; tool auth, rate limits, output schemas; memory backends; runtime config; telemetry (OTEL); LLM-as-judge evaluation; compliance block; enriched context.jsonld; four new examples (orchestrator pipeline + code review swarm). Backward-compatible: all new fields are optional. |
| 2.1.0 | 2026-06 | `auth.vault_ref` (AWS/HCP/Azure/GCP/1Password vault integration); `required_capabilities[]` (capability negotiation); `model.params.extended` (provider-specific pass-through). All backward-compatible. |
| 3.0.0 | 2026-06 | `agent-state.schema.json` — companion checkpoint schema for live state, pause/resume, cross-platform migration; streaming handoff wire format (§S). |
| 3.1.0 | 2026-06 | `platform-manifest.schema.json` — capability advertisement and negotiation (§U); CBOR binary encoding (§T). |
| 3.2.0 | 2026-06 | Structured **Condition** type (§V) for `when`/`handoff.condition`/`filter`/`hitl.trigger` — deterministic `jsonpath`/`jmespath`/`cel`/`jsonlogic`/`always`/`never` expressions, with bare strings demoted to advisory hints. Provider extensibility: `openrouter` + `vertex_ai` enum values, plus `model.provider_id` and `model.base_url` to make `provider: "custom"` deterministically routable. All backward-compatible (string conditions still validate). |
| 3.3.0 | 2026-06 | Reserved extension namespace (§W): `x-*` keys and `_comment` at document root of all three schemas. |
| 3.4.0 | 2026-06 | Community **extension registries** (§X) with IANA-style registration policies; **conformance self-certification** program (§Y) + `conformance-report.schema.json`; bidirectional OpenAI Assistants converter; RFC 2119 terminology + §Z references. Backward-compatible. |
| 3.5.0 | 2026-12-15 | Renamed from AAIF to **ADEF**, with the old names as deprecated aliases (§AB). **Outcome verification** (§AA): `agent.outcome_contracts[]` and `outcome-verification.schema.json`. Corrected prior art (§N) and MCP guidance (§G); the OpenAI Assistants converter is now legacy. Two-way converter for Open Agent Specification (§N). **Signatures** as detached JWS with a key id (§AC), **outcome summaries** (§AD), **Agent Skills references** (§AE), new capabilities, and a mapping to the OpenTelemetry GenAI conventions (§J). Backward-compatible. |

---

## P. FAQ

**Does this replace MCP?**
No — MCP is a tool invocation protocol. ADEF packages a complete agent definition and *references* MCP as one of four tool protocols.

**Does this replace LangGraph / CrewAI / AutoGen?**
No — those are execution runtimes. ADEF is the portable definition format. Think of it as the "agent Dockerfile" that any runtime can build from.

**Can two platforms exchange live running state?**
Yes, from v3. Export an Agent State document using `agent-state.schema.json`. It captures conversation history, memory snapshot, pipeline position, pending tool calls, and subagent states. The receiving platform imports the document and resumes execution. See §Q for the full protocol.

**How does provider routing work in practice?**
The executing platform implements a routing layer that reads `model.provider`, `model.preferred`, `model.fallbacks[]`, and `model.routing_strategy`. It selects a model, calls the appropriate provider SDK, and returns a unified response. LiteLLM is a widely used implementation of this pattern.

**What happens when a constraint conflicts with a tool output?**
The runtime's constraint enforcement layer intercepts the output before it reaches the user and either rewrites it, redacts it, or raises an error, depending on `compliance.safety_level`.

**Are ADEF agent IDs stable?**
Yes. `agent_id` is assigned once at creation and MUST NOT change on import/export. Platforms should use it as the canonical deduplication key.

**What if the receiving platform does not support a required capability?**
The platform MUST either refuse to import the agent with a descriptive error listing the unsupported capabilities, or import with a prominent warning and disable the dependent features. Silent capability stripping is a conformance violation.

**How do vault secrets work?**
Declare `auth.vault_ref` with the vault provider, path, and optional key. The runtime resolves the secret at execution time using its own configured vault credentials. The secret value MUST NOT appear in the ADEF document. Both `env_var` and `vault_ref` may be declared; `vault_ref` takes precedence.

---

## Q. Agent State & Checkpointing

ADEF v3 introduces a companion schema — `agent-state.schema.json` — for capturing, serialising, and restoring the complete execution state of a running agent. This enables three use cases:

1. **Pause and resume** — an operator pauses a running agent (e.g. for inspection or rate-limit cooldown), captures a checkpoint, and resumes it later on the same or a different platform.
2. **Cross-platform live migration** — an agent running on LangGraph is exported mid-run and imported into CrewAI, which resumes execution at the exact pipeline step where the agent was paused.
3. **Crash recovery** — if the runtime crashes, the last checkpoint is used to restart the agent without replaying the full conversation.

### Agent State document structure

| Field | Type | Description |
|-------|------|-------------|
| `state_id` | uuid | ✓ Unique checkpoint ID. New UUID per checkpoint, even for the same run. |
| `agent_id` | uuid | ✓ Links to the agent definition (agent.schema.json). |
| `run_id` | uuid | Groups all checkpoints for one execution run. |
| `agent_version` | string | Agent definition version at capture time. |
| `checkpoint_at` | datetime | ✓ UTC timestamp of capture. |
| `status` | enum | ✓ `running` / `paused` / `awaiting_approval` / `awaiting_tool_result` / `completed` / `failed` / `migrating` |
| `iteration` | integer | Current agentic loop count. Runtime enforces `max_iterations` on restore. |
| `pipeline_position` | object | `{current_step, completed_steps[], remaining_steps[], current_subagent, parallel_slot}` |
| `conversation[]` | array | Full message history. Each item: `{role, content, tool_call_id, tool_name, token_count, timestamp}`. On restore, truncate from the oldest end if the model context window is smaller. |
| `memory_snapshot[]` | array | All in-scope memory items: `{scope, key, content, backend, captured_at, ttl_remaining_seconds}`. Vector embeddings are NOT serialised — re-computed on restore. |
| `pending_tool_calls[]` | array | In-flight or queued tool calls: `{id, tool_name, arguments, status, submitted_at, callback_url}`. |
| `subagent_states[]` | array | Per-subagent summaries: `{alias, agent_id, state_id, status, output}`. For deep migration, each active subagent exports its own Agent State document. |
| `variables` | object | Named task-scope variables (free-form key-value). |
| `approval_request` | object | Present when `status = "awaiting_approval"`. Contains `{trigger_description, pending_action, requested_at, timeout_at, approver_hint}`. |
| `error` | object | Present when `status = "failed"`. Contains `{code, message, step, occurred_at, retries_remaining, stack_trace}`. |
| `provenance` | object | `{source_platform, source_runtime_version, captured_by, target_platform, migration_token, checksum}`. `checksum` is a SHA-256 hex digest of the canonical JSON (excluding the checksum field itself). The receiving platform MUST verify it before restoring. |

### Migration protocol

A cross-platform migration follows these steps:

```
1. Source platform captures Agent State (status = "paused" or "migrating")
2. Source platform issues a short-lived migration_token (signed, expiry ≤ 15 minutes)
3. Agent State document is transferred to the receiving platform (out-of-band: API, file, message queue)
4. Receiving platform verifies: checksum, migration_token, and that agent_id matches a known agent definition
5. Receiving platform imports the state: loads memory, restores conversation, resumes at pipeline_position.current_step
6. Receiving platform re-issues any pending_tool_calls that are still in-flight (or marks them timed-out)
7. Execution resumes
```

### Security requirements for Agent State

- The `migration_token` MUST be a signed, short-lived token. The receiving platform MUST verify the signature before accepting state.
- The `checksum` MUST be verified before restoring. A checksum mismatch indicates tampering or corruption.
- Memory items with `scope = "session"` MUST NOT be restored into a different user's session.
- The `stack_trace` field SHOULD be stripped before exporting a checkpoint from the originating platform.
- Agent State documents contain conversation history and memory, which may include PII. Apply the same `compliance.pii_handling` policy that governs the agent definition.

---

## R. Capability Negotiation

The `agent.required_capabilities[]` field (v2.1) declares what the agent needs from its executing runtime. A platform MUST check all declared capabilities before accepting an agent definition.

### Standard capability vocabulary

Capabilities use a dot-namespaced string format: `<category>.<capability>`.

| Capability string | Category | Meaning |
|-------------------|----------|---------|
| `tool.function` | Tool | In-process function calling |
| `tool.mcp` | Tool | Model Context Protocol tool invocation |
| `tool.http` | Tool | Raw HTTP tool calls |
| `tool.openapi` | Tool | OpenAPI spec parsing and invocation |
| `memory.vector` | Memory | Any vector storage backend |
| `memory.redis` | Memory | Redis backend specifically |
| `memory.postgres` | Memory | PostgreSQL backend specifically |
| `memory.pinecone` | Memory | Pinecone vector backend |
| `memory.qdrant` | Memory | Qdrant vector backend |
| `orchestration.parallel` | Orchestration | Parallel subagent fan-out |
| `orchestration.handoff` | Orchestration | Mid-run handoff between agents |
| `orchestration.pipeline` | Orchestration | Sequential pipeline execution |
| `orchestration.consensus` | Orchestration | Consensus/voting mechanisms |
| `telemetry.otel` | Observability | OpenTelemetry tracing |
| `compliance.data_residency` | Compliance | Enforced data residency routing |
| `compliance.hitl` | Compliance | Human-in-the-loop approval gates |
| `compliance.audit_log` | Compliance | Immutable audit logging |
| `io.streaming` | IO | Streaming token output |
| `io.async` | IO | Async execution with job ID |
| `io.batch` | IO | Batch input mode |
| `auth.vault` | Security | External vault secret resolution (`vault_ref`) |
| `state.checkpoint` | State | Agent State checkpoint capture (v3) |
| `state.restore` | State | Agent State restore and resume (v3) |
| `outcome.verification` | Outcome | Runs are identified and timed so that outcome records can refer to them; contracts are passed to the configured verifier (v3.5, §AA) |
| `outcome.summaries` | Outcome | The platform can state how many runs a contract applied to in a period (v3.5, §AD) |
| `skill.agentskills` | Skill | Loads the Agent Skills in `agent.skill_refs[]` (v3.5, §AE) |
| `skill.mcp` | Skill | Loads a skill from a `skill://` URI on an MCP server (v3.5, §AE) |
| `signature.verify` | Security | Verifies `signatures[]` on import (v3.5, §AC) |

### Platform behaviour on unsatisfied capabilities

| Safety level | Behaviour when a required capability is unsatisfied |
|--------------|-----------------------------------------------------|
| `minimal` | Log a warning and continue (capability is silently skipped). |
| `standard` | Import the agent but disable the feature; surface a warning in the operator UI. |
| `strict` | Reject the import with a descriptive error listing unsatisfied capabilities. |
| `regulated` | Reject the import. Failure is audit-logged. |

Platforms SHOULD publish a machine-readable list of the capabilities they support, using the same vocabulary, so agents can be matched to compatible platforms automatically.

---

## S. Streaming Handoff Wire Format

ADEF v3 defines a wire format for streaming state transfer during live handoffs. This is used when an agent must be handed off mid-generation — e.g. when a streaming response must continue without interruption on a new platform.

### Media type

```
Content-Type: application/x-adef-handoff+ndjson
```

This type is not registered with IANA. Receivers MUST also accept the earlier name `application/x-aaif-handoff+ndjson` throughout 3.x (§AB).

Each line is a newline-delimited JSON (NDJSON) object with a `type` discriminator field.

### Message types

| `type` | Purpose | Required fields |
|--------|---------|-----------------|
| `handoff_init` | Opens the stream; declares metadata. | `state_id`, `agent_id`, `run_id`, `source_platform`, `migration_token` |
| `context_chunk` | Sends a slice of the conversation history. | `index`, `messages[]` (array of conversation items) |
| `memory_item` | Sends one memory item. | `scope`, `key`, `content` |
| `pipeline_state` | Sends pipeline position and variables. | `pipeline_position`, `variables`, `iteration` |
| `pending_tool` | Sends one pending tool call. | `id`, `tool_name`, `arguments`, `status` |
| `subagent_ref` | References an active subagent's state. | `alias`, `agent_id`, `state_id` |
| `handoff_complete` | Closes the stream successfully. | `checksum` (SHA-256 of the full reconstructed Agent State) |
| `handoff_error` | Terminates the stream with an error. | `code`, `message` |

### Example stream

```ndjson
{"type":"handoff_init","state_id":"d7e8...","agent_id":"a1b2...","run_id":"e8f9...","source_platform":"LangGraph","migration_token":"eyJhbGci..."}
{"type":"context_chunk","index":0,"messages":[{"role":"system","content":"You are..."},{"role":"user","content":"..."}]}
{"type":"context_chunk","index":1,"messages":[{"role":"assistant","content":"..."},{"role":"tool","content":"...","tool_call_id":"call_abc"}]}
{"type":"memory_item","scope":"user","key":"company_name","content":"Rivera Consulting"}
{"type":"pipeline_state","pipeline_position":{"current_step":"send_reminders","completed_steps":["list_overdue_invoices"]},"variables":{"invoices_count":"3"},"iteration":3}
{"type":"handoff_complete","checksum":"a3f7c21e..."}
```

### Security requirements

- The receiving platform MUST verify the `migration_token` before processing any subsequent messages.
- If a `handoff_error` message is received, the receiving platform MUST discard all accumulated state and NOT resume execution.
- The stream MUST be transmitted over TLS (HTTPS/WSS). Plaintext streaming handoffs are non-conformant.
- The `checksum` in `handoff_complete` MUST be verified against the reconstructed Agent State before execution is resumed.


## T. Binary Encoding (CBOR)

ADEF documents are canonically JSON. For bandwidth-constrained transports — embedded runtimes, IoT-adjacent edge deployments, high-throughput agent mesh bus — implementations MAY encode ADEF documents as **CBOR** (Concise Binary Object Representation, [RFC 8949](https://www.rfc-editor.org/rfc/rfc8949)).

### Rules

1. **Logical structure is identical.** Field names, enum values, required/optional semantics, and all constraints in `agent.schema.json` and `agent-state.schema.json` apply without modification to CBOR-encoded documents.
2. **No separate schema.** There is no `agent.cbor-schema`; validators round-trip to JSON before schema validation.
3. **Media type.** CBOR-encoded ADEF documents use the media type `application/cbor` with a content-type parameter: `application/cbor; profile="https://schemacommons.org/SC-006/cbor"`.
4. **Diagnostic notation.** When displaying or logging a CBOR-encoded ADEF document, use CBOR diagnostic notation (RFC 8949 §8) — human-readable but lossless.
5. **Integer key maps.** Implementations MUST NOT use integer keys (CBOR Major Type 0 map) as a compression scheme. Field names remain UTF-8 text strings so that JSON round-trips are lossless.
6. **Interop requirement.** Any platform claiming ADEF conformance at **Portable** level or above that accepts CBOR-encoded agent definitions MUST also accept the equivalent JSON encoding and produce identical behaviour.

### Reference

A conformance-tested Python converter is available via the `adef` reference implementation:

```python
import cbor2, json
from adef import validate

# JSON → CBOR
with open("invoice-chaser.json") as f:
    data = json.load(f)
errors = validate(data)
if not errors:
    cbor_bytes = cbor2.dumps(data)

# CBOR → JSON (round-trip)
decoded = cbor2.loads(cbor_bytes)
assert decoded == data
```

---

## U. Platform Manifest and Capability Advertisement

A platform that accepts ADEF agent definitions SHOULD publish a **Platform Manifest** — a machine-readable document describing the platform's capabilities. The manifest allows orchestrators, CI/CD pipelines, and agent management systems to perform capability negotiation _before_ dispatching an agent to a runtime.

### Schema

Platform manifests validate against `schema/platform-manifest.schema.json` (introduced in v3.1). The manifest is a JSON document with `sc_standard: "SC-006"` and a `platform` block covering:

| Section | Key fields |
|---------|-----------|
| Identity | `name`, `version`, `vendor`, `manifest_url` |
| Conformance | `adef_conformance_level`, `adef_versions_supported` |
| Tool capabilities | `capabilities.tool.*` — supported protocols and parallel calls |
| Memory capabilities | `capabilities.memory.*` — which backends are available |
| Model capabilities | `capabilities.model.providers[]`, `routing_strategies[]` |
| Orchestration | `capabilities.orchestration.*` — topologies, `max_subagents`, and `condition_languages[]` (which Condition langs from §V the platform evaluates) |
| Auth / Vault | `capabilities.auth.vault.providers[]` — which vault providers the platform resolves |
| State | `capabilities.state.checkpoint`, `live_migration`, `streaming_handoff` |
| Compliance | `capabilities.compliance.data_residency_regions[]`, PII/HITL/audit support |
| Intake endpoint | `platform.intake_endpoint` — URL to POST an ADEF definition for import |

### Publication convention

Platforms SHOULD publish the manifest at a well-known URL path: `/.well-known/adef-manifest.json` (up to 3.4 `/.well-known/aaif-manifest.json`; see §AB). Alternatively, the manifest URL may be advertised in API documentation.

### Capability negotiation workflow

1. Orchestrator fetches the target platform's manifest.
2. For each entry in `agent.required_capabilities[]`, the orchestrator checks whether the capability is present and `true` in the manifest's `capabilities` block.
3. Vault capabilities are checked as: `agent.tools[*].auth.vault_ref.provider` ∈ `manifest.platform.capabilities.auth.vault.providers[]`.
4. If all required capabilities are satisfied: dispatch the agent.
5. If one or more capabilities are unsatisfied: consult `agent.compliance.safety_level`:
   - `minimal` / `standard` → log a warning, dispatch with degraded functionality.
   - `strict` / `regulated` → abort dispatch; return a structured error to the caller.

### Example

See `examples/platform-manifest.json` for a full example manifest at `Stateful` conformance level.

---

## V. Condition Expressions (routing & gating)

Several fields decide *whether* or *when* something runs: `orchestration.subagents[].when`, `orchestration.handoff[].condition`, `events.triggers[].filter`, and `compliance.human_in_the_loop.trigger`. Each accepts the shared **Condition** type, which has two forms.

### Two forms — prefer the structured one

**1. Structured (RECOMMENDED — deterministic, portable).** An object naming an expression language and an expression:

```json
{ "lang": "jsonpath", "expr": "$.task.type", "nl": "task type is code_review" }
```

| `lang` | `expr` shape | Evaluation |
|--------|--------------|-----------|
| `jsonpath` | string | Evaluate the JSONPath query against the input/payload; truthy if it yields a non-empty result. |
| `jmespath` | string | Evaluate the JMESPath query; truthy if the result is truthy. |
| `cel` | string | [Common Expression Language](https://github.com/google/cel-spec) boolean expression. |
| `jsonlogic` | object | A [JsonLogic](https://jsonlogic.com) rule evaluated against the payload. |
| `always` | *(omitted)* | Constant `true`. |
| `never` | *(omitted)* | Constant `false`. |

`expr` is REQUIRED for `jsonpath`/`jmespath`/`cel`/`jsonlogic` and MUST be omitted (or ignored) for `always`/`never`. The optional `nl` field is a human-readable description for logs and UIs — it is advisory; the structured `expr` is authoritative.

**2. String (natural-language hint — non-deterministic).** A bare string is accepted for authoring convenience and backward compatibility:

```json
"when": "after all three reviewers complete"
```

A string condition is a **hint only**. Different runtimes interpret it differently (or via an LLM), so it MUST NOT be relied on for portable, reproducible routing. Runtimes SHOULD emit a portability warning when they route on a string condition.

### Normative rules

- A runtime that supports a declared `lang` MUST evaluate the structured form deterministically and MUST NOT fall back to an LLM interpretation of `nl`.
- A runtime that does **not** support a declared `lang` MUST treat the condition as unsatisfiable-unknown and apply the same behaviour as an unsatisfied `required_capabilities` entry per the agent's `compliance.safety_level` (§R): `minimal`/`standard` MAY degrade with a warning; `strict`/`regulated` MUST reject the agent.
- Authors targeting **Portable** conformance or above SHOULD use the structured form for every condition that affects control flow. The string form is acceptable for `always`-style or purely advisory cases.
- `orchestration.consensus.referee_agent` is **not** a condition — it is a structured agent reference (ID or alias), already deterministic.

### Recommended `lang` support

A conforming runtime SHOULD support at least `always`, `never`, and one of `jsonpath`/`jmespath`/`cel`. Platforms SHOULD advertise supported condition languages in their Platform Manifest (§U).

---

## W. Extension keys & forward compatibility

ADEF documents are validated strictly: every object uses `additionalProperties: false`, so an unrecognised key is a validation error. This catches typos and silent data loss. But strictness without an escape hatch blocks tools from attaching their own metadata and makes forward-compatibility brittle. ADEF therefore reserves an **extension namespace** at the document root of all five schemas.

### Reserved keys

- **`x-*`** — any property whose name begins with `x-` is an **extension key**. It carries vendor-, tool-, or platform-specific metadata. Extension values are opaque to the standard.
- **`_comment`** — a non-normative, human-readable annotation (string). Equivalent to a code comment; ignored by runtimes.

These are permitted at the **document root**. Finer-grained vendor data SHOULD instead use the existing typed mechanisms: `tags[]` and `skills[]` for labels, and `model.params.extended` for provider-specific sampling parameters.

### Normative rules

- A conforming runtime **MUST ignore** any extension key it does not understand, and **MUST NOT** let an unknown `x-*` key change agent behaviour, routing, or safety decisions.
- A runtime **MUST NOT** reject a document solely because it carries `x-*` or `_comment` keys.
- Extension keys **MUST NOT** be used to smuggle behaviour that a future MINOR version might standardise under a normative name; when a concept is standardised, authors SHOULD migrate off the `x-` key.
- Tooling that re-serialises a document SHOULD round-trip unknown `x-*` keys unchanged (preserve-on-passthrough) so that metadata is not lost in transit.

### Validator metadata

`x-sc-schema` is a validator hint that names the target schema file for a multi-schema conformance harness (e.g. `"agent.schema.json"`). It lives in the `x-` namespace and is therefore valid in any document, but it is **harness metadata, not agent data** — conformance tooling MAY strip it (and `_comment`) before validating. Because the extension namespace makes both keys schema-legal, stripping is an optimisation, not a correctness requirement: a conformance fixture with a real rule violation now rejects for that violation whether or not annotation keys were stripped first.

---

## X. Extension Registries & Registration Policy

ADEF has a handful of **open extension points** — places where the ecosystem keeps inventing new values: LLM providers, runtime capabilities, condition languages, vault providers, memory backends, tool protocols. If every new value required a new schema version, the standard would either ossify or fragment into vendor forks. ADEF instead borrows the mechanism that has kept IANA's IP, MIME, and HTTP registries stable and open for decades: the normative schema enumerates a *recommended* set, and a **community registry** holds the authoritative living list.

### The registries

Each registry is a machine-readable JSON file under [`registries/`](registries/), validated against [`registries/registry.schema.json`](registries/registry.schema.json):

| Registry | Extension point | Policy |
|----------|-----------------|--------|
| `providers.json` | `model.provider` | Specification Required |
| `capabilities.json` | `required_capabilities[]`, manifest capabilities | Expert Review |
| `condition-languages.json` | Condition `lang` (§V) | Specification Required |
| `vault-providers.json` | `auth.vault_ref.provider` | Specification Required |
| `memory-backends.json` | `memory[].backend` | Specification Required |
| `tool-protocols.json` | `tools[].protocol` | Standards Action |

### Relationship between the schema enum and the registry (normative)

- The `enum` in `agent.schema.json` for each extension point is a **convenience subset**, not a closed world. It MUST be a subset of the `status: "standard"` entries in the corresponding registry. `tools/test_registries.py` enforces this in CI.
- A value that is registered as `standard` but not yet in the schema `enum` is **conformant**. Runtimes SHOULD accept it. (The enum is widened to match the registry on the next MINOR release; the registry is authoritative in the interim.)
- A value that is in neither the enum nor the registry MUST be carried through the documented escape hatch — `model.provider: "custom"` + `model.provider_id` for providers, or an `x-` extension key (§W) for other metadata — never by inventing an unregistered bare enum value.

### Identifier status

`standard` (ratified, rely on it) · `provisional` (usable, may change — prefer the `custom` escape hatch until promoted) · `deprecated` (back-compat only) · `reserved` (name held, not yet usable).

### Registration policies

| Policy | Requirement to add an entry |
|--------|-----------------------------|
| **First Come First Served** | Unique id + one-line description. |
| **Specification Required** | The above + a stable public spec/API/docs URL. |
| **Expert Review** | The above + a standard Editor's sign-off that the entry is orthogonal and well-scoped. |
| **Standards Action** | A normative schema change shipped in a new MINOR version (every runtime must implement it). |

### How to register

Open a PR adding an entry to the relevant file (see [`registries/README.md`](registries/README.md)), default `status: "provisional"`, run `python tools/test_registries.py`, title it `SC-006: register <registry> id '<id>'`. Lazy consensus applies (§GOVERNANCE): no Editor objection within 14 days = accepted. **No registration is needed to experiment** — `custom`/`provider_id` and `x-` keys are always valid.

### IANA-style considerations (for formal publication)

This section IS the "IANA Considerations" of ADEF. A future IETF Internet-Draft or W3C submission would point an external registry operator at these files. Until then the registries are operated by the Schema Commons Steering Council under the policies above.

---

## Y. Conformance & Self-Certification

Conformance is **per level** (§M) and is **self-certified**: there is no central certifying authority, mirroring how a project claims "valid HTML5" or "OCI-compliant." Credibility comes from the claim being *machine-checkable against a public test suite*, not from a gatekeeper.

### What a conformance claim means

A platform claims a level L for a direction (`producer`, `consumer`, or `both`):

- **Producer** at level L: every ADEF document the platform **exports** validates against `agent.schema.json` and satisfies the level-L predicates in §M.
- **Consumer** at level L: the platform **imports and honours** every construct required at level L — including the normative MUSTs for that level (e.g. a Consumer at *Portable* enforces `constraints[]`; at *Enterprise* it enforces `compliance` and audit logging; unsupported `required_capabilities[]` are handled per the agent's `safety_level`, §R).

### The public test suite

The normative test corpus is [`tests/conformance/`](tests/conformance/): every file in `valid/` MUST validate, every file in `invalid/` MUST be rejected. The suite enforces the `uuid` and `date-time` formats, which JSON Schema validators treat as annotations unless told otherwise. Run it with:

```bash
python tools/test_conformance.py
```

The files in `invalid-semantic/` pass JSON Schema but break a rule of §AA.5; they apply to platforms that support outcome verification.

A platform SHOULD additionally pass round-trip tests for any framework it converts to and from.

### Self-certification report

A platform publishes a **Conformance Report** validating against [`schema/conformance-report.schema.json`](schema/conformance-report.schema.json), at the well-known path `/.well-known/adef-conformance.json` (up to 3.4 `/.well-known/aaif-conformance.json`; see §AB). The report states the claimed level, direction, ADEF versions, test-suite result, and supported registries/capabilities. Orchestrators and the [ADOPTERS.md](ADOPTERS.md) registry consume it. See `examples/conformance-report.json` and [CONFORMANCE.md](CONFORMANCE.md) for the full process.

---

## AA. Outcome verification

*Introduced in 3.5. Optional, and outside the conformance levels of §M.*

### AA.1 Purpose

A run can finish without errors while the result it was meant to bring about never happens: the mail API accepted the message, but the customer never received it. A trace (§J) shows what the agent did. An evaluation (§K) scores what the agent produced. Neither shows whether the intended result occurred.

Outcome verification adds two things:

1. **Outcome contracts**, which state before a run what should be true afterwards, and where and how that is checked.
2. **Outcome verification records**, which state after a run what an independent check found.

### AA.2 Declaring the outcome

An outcome MUST be declared before the run starts, in one of two ways:

- **In the agent definition**, as an entry in `agent.outcome_contracts[]` (§D). The record refers to it with `contract_id`. A change to a contract MUST come with a new `agent.version`, and definitions that declare contracts SHOULD declare a version.
- **For one run only**, as `run_contract` inside the record, when the expected result is not known at the time the agent is defined. It has the same fields, with `declared_at` in place of `id`.

```json
"outcome_contracts": [
  {
    "id": "reminders-accepted",
    "expected_outcome": "For every overdue invoice in scope, the customer's mail server accepted exactly one reminder.",
    "source": "mail-gateway-delivery-log",
    "source_type": "independent_monitor",
    "method": "Compare the invoices selected for this run with the gateway's delivery records, matched on invoice number.",
    "window": { "opens_after_seconds": 900, "closes_after_seconds": 604800 }
  }
]
```

`expected_outcome` SHOULD be phrased so that a check can answer yes or no. The optional `window` is the period, counted from the end of the run, in which the check is meaningful. Before it opens, absence of the outcome proves nothing; after it closes, the source can no longer be relied on.

### AA.3 The record

Records validate against [`schema/outcome-verification.schema.json`](schema/outcome-verification.schema.json). One record covers **one outcome of one run**; a run with several contracts has several records.

| Field | Req | Description |
|-------|-----|-------------|
| `sc_standard`, `sc_version` | ✓ | As in every ADEF document. |
| `verification_id` | ✓ | UUID of this record. |
| `agent_id` | ✓ | The agent that was executed. |
| `agent_version` | (✓) | Version of the definition. Required if the definition declares one. |
| `agent_definition_digest` | | `sha256:` digest over the RFC 8785 canonical JSON of the definition document without its signature fields (§AC.1). Signing a definition, or signing it again, does not change the digest. |
| `run_id` | ✓ | The run, as in Agent State (§Q). |
| `run_started_at`, `run_ended_at` | ✓, (✓) | Run times. The end is required if the contract has a window. |
| `trace_context` | | `{traceparent, tracestate}` (W3C Trace Context). Links to the trace without copying it. |
| `contract_id` *or* `run_contract` | ✓ | The declared outcome. Exactly one of the two. |
| `verifier` | ✓ | `{type, id, agent_id}`; `type` is `system` or `human`. |
| `verdict` | ✓ | `verified` / `not_achieved` / `unable_to_confirm` |
| `reason`, `reason_detail` | (✓) | Only with `unable_to_confirm`, and then `reason` is required: `source_unavailable` / `outside_verification_window` / `insufficient_evidence` / `other`. |
| `verified_at` | ✓ | When the verdict was reached. |
| `evidence[]` | (✓) | `{source, source_type, observed_at, description, reference, uri, digest}`. Required for `verified` and `not_achieved`. |
| `supersedes` | | `verification_id` of the record this one replaces. |
| `signatures[]` | | Signatures by the verifier over the record (§AC). |

### AA.4 Verdicts and independence

| Verdict | Meaning | Needs |
|---------|---------|-------|
| `verified` | Independent evidence shows that the outcome occurred. | Evidence from the declared source |
| `not_achieved` | Independent evidence shows that it did not occur. | Evidence from the declared source |
| `unable_to_confirm` | The check could not settle it either way. | A reason |

- A definitive verdict (`verified` or `not_achieved`) MUST cite at least one evidence item whose `source_type` is not `agent_output`, and at least one item MUST come from the source declared in the contract.
- `agent_output` covers everything the executing agent wrote or relayed. That includes tool-call results that reached the verifier through the agent, and the opinion of an LLM judge that saw only such material. Such items MAY be included for comparison; they never carry a verdict.
- A missing observation MUST NOT be reported as `not_achieved`. If the source could not be read, or was read outside the window, the verdict is `unable_to_confirm`.
- Consumers MUST NOT treat `unable_to_confirm` as failure or as success. In particular, they MUST NOT repeat an action automatically because of it unless the action is idempotent.

### AA.5 Rules beyond JSON Schema

These compare fields or documents, so a schema validator cannot check them. Producers of records MUST comply with them, and consumers that act on a verdict MUST check those for which they have the documents.

1. `run_contract.declared_at` is earlier than `run_started_at`.
2. `contract_id` names an entry in the definition with the record's `agent_id` and `agent_version`. Contract ids are unique within a definition. If `agent_definition_digest` is present, it matches.
3. The verifier is not the executing agent: neither `verifier.id` nor `verifier.agent_id` identifies the record's `agent_id`. The two MAY run on the same platform, but the verifier SHOULD read the source with its own credentials.
4. For a definitive verdict, at least one evidence item has the contract's `source` and `source_type` and was observed at or after `run_started_at`.
5. If the contract has a window, that item was observed before the window closed and, for `not_achieved`, after it opened. An early observation that the outcome occurred is sufficient for `verified`.
6. No evidence is observed after `verified_at`, `run_ended_at` is not before `run_started_at`, and a window does not close before it opens.
7. A record that supersedes another has the same `agent_id`, `agent_version`, `run_id` and contract, is not older, and does not supersede itself.

The reference implementation checks them:

```bash
python -m adef check-outcome examples/outcome-verified.json --definition examples/invoice-chaser.json
```

### AA.6 Later checks

Records are **immutable**. A later check produces a new record with a new `verification_id` and `supersedes`. The record that no other record supersedes is the current finding. A typical case is an outcome that takes time: the first check returns `unable_to_confirm` with `outside_verification_window`, and the second settles it.

### AA.7 What a record does not show

- **Causation.** A verified outcome occurred; it does not follow that the agent brought it about.
- **Truth of the evidence.** `digest` shows that stored evidence has not changed, and a signature shows who issued the record. Neither shows that the observation was correct.
- **Declaration in advance, by itself.** `declared_at` is the producer's own statement. A contract in a versioned definition, with `agent_definition_digest`, is stronger, and stronger still if the definition is signed or published before the run.

### AA.8 Security and privacy

- Evidence often contains personal data. Records SHOULD refer to evidence rather than copy it, the definition's `compliance.pii_handling` applies to them, and `verifier.id` SHOULD be a role or pseudonymous identifier instead of a person's name.
- Evidence `uri` values MUST NOT contain credentials or signed access tokens. Consumers MUST treat them as untrusted.
- An executing agent that can write to the declared source can fabricate its own evidence. Choose a source the agent cannot alter, or state the limitation in the contract's `method`.

### AA.9 Runtimes without support

A runtime that does not support outcome verification MUST preserve `outcome_contracts[]` when it re-serialises a definition, and SHOULD report at import that the contracts will not be checked. It MUST NOT produce records on the basis of the agent's own output.

Examples: [`outcome-verified.json`](examples/outcome-verified.json), [`outcome-not-achieved.json`](examples/outcome-not-achieved.json) and [`outcome-unable-to-confirm.json`](examples/outcome-unable-to-confirm.json), all for the contracts in [`invoice-chaser.json`](examples/invoice-chaser.json).

---

## AB. Naming and deprecated aliases

Until 3.4.0 this standard was called AAIF, Autonomous Agent Interchange Format. It was renamed in 3.5.0 because the Agentic AI Foundation uses the same acronym.

**Unchanged:** the number SC-006 and the `sc_standard` value, all schema `$id`s under `https://schemacommons.org/SC-006/`, and the vocabulary URIs.

**Renamed:** the identifiers below. The old names are deprecated, remain valid throughout 3.x, and will be removed in 4.0.

| Where | Name since 3.5 | Deprecated alias |
|-------|----------------|------------------|
| Conformance report | `report.adef_versions` | `report.aaif_versions` |
| Platform manifest | `platform.adef_conformance_level` | `platform.aaif_conformance_level` |
| Platform manifest | `platform.adef_versions_supported` | `platform.aaif_versions_supported` |
| Well-known paths | `/.well-known/adef-manifest.json`, `/.well-known/adef-conformance.json` | `/.well-known/aaif-manifest.json`, `/.well-known/aaif-conformance.json` |
| Handoff media type (§S) | `application/x-adef-handoff+ndjson` | `application/x-aaif-handoff+ndjson` |
| Spans and metrics (§J) | `adef.agent.*`, `adef_agent_*` | `aaif.agent.*`, `aaif_agent_*` |
| Registry names (§X) | `adef-*` | `aaif-*` |
| JSON-LD prefix | `adef:` | `aaif:` (same URI) |
| Python package | `adef` | `aaif` |
| Assistants metadata key (legacy converter) | `x-adef` | `x-aaif` |

- Consumers MUST accept both names throughout 3.x. If a document has both, the new name takes precedence.
- Producers SHOULD write the new names. A document that a 3.4 consumer must still be able to read should use the old names only, because 3.4 schemas reject the new ones.
- Platforms SHOULD serve both well-known paths during 3.x. Consumers SHOULD try the `adef` path first.
- Runtimes MAY emit spans and metrics under both names during the transition.

---

## AC. Signatures

**v3.5.** Optional. One way to sign every ADEF document, so that a receiver can tell who vouches for it.

### AC.1 Format

A signature is a JSON Web Signature [RFC 7515] in compact serialization with a detached payload: `<protected header>..<signature>`, both parts base64url without padding, and nothing between the two dots.

- The **payload** is the RFC 8785 canonical JSON of the document without its signature fields: `signature` and `signatures` at the root and in `provenance`. If that leaves `provenance` empty, `provenance` is left out as well. The payload is not transmitted; the verifier computes it from the document.
- The **protected header** MUST contain `alg` and `kid`. It MUST NOT contain `crit` or `b64`.
- Implementations that sign or verify MUST support `alg` `EdDSA` with Ed25519 [RFC 8037], and MAY support others.

Signatures are stored as an array of such strings: in `signatures[]` at the root of an outcome verification record and an outcome summary, and in `provenance.signatures[]` of an agent definition. Because no signature covers another, several parties can sign the same document, in any order, and a signature can be added later. `agent_definition_digest` and `records_digest` are taken over the same payload, so signing never changes a digest.

`provenance.signature`, the single string of earlier versions, names neither a key nor an algorithm. It is deprecated; producers SHOULD write `signatures[]`.

SC-014 (ACPM) profiles use this format unchanged in their own `provenance.signatures[]`, so the same keys and tools serve both, and the reference tooling signs and verifies them.

### AC.2 Verifying

1. Compute the payload from the document as received.
2. For each signature, read `kid` from the protected header and look the key up **among the keys the verifier already trusts** for this purpose: a JWK Set [RFC 7517] obtained from the publisher out of band, from a registry entry (SC-013), or from the operator's own configuration.
3. Verify the JWS over `<protected header>.<base64url(payload)>`.

A verifier MUST NOT take a key from the document it is verifying, and MUST NOT trust a key only because a header names where to fetch it. A document is accepted if at least one signature verifies under a trusted key and none fails; a signature whose key the verifier does not know is neither. What a missing or unknown signature means is the receiver's policy; §L recommends verifying before running an agent from an untrusted source.

```bash
python -m adef keygen --kid acme-2026 --private key.jwk --public keys.json
python -m adef sign   agent.json --key key.jwk
python -m adef verify agent.json --jwks keys.json
```

### AC.3 What a signature shows

That the holder of a key signed exactly these bytes. It does not show that an agent is safe, that an outcome record's evidence is true, or that a summary's counts are complete. Whether the key belongs to the party it claims to be depends entirely on where the verifier got it.

---

## AD. Outcome summaries

**v3.5.** Optional. A summary counts the outcome verification records (§AA) of one agent for one outcome contract over a period. It answers the question a buyer or auditor asks first: how often did this agent do what it was meant to do, according to someone who checked? Schema: `outcome-summary.schema.json`.

### AD.1 The document

| Field | Req | Description |
|-------|-----|-------------|
| `sc_standard`, `sc_version` | ✓ | `"SC-006"` and the schema version. |
| `summary_id` | ✓ | UUID of this summary. Summaries are immutable. |
| `agent_id` | ✓ | The agent whose runs are counted. |
| `agent_version` | | If present, only runs of this version are counted. |
| `contract_id` | ✓ | The outcome contract. One summary covers one contract. |
| `expected_outcome` | | Copy of the contract's text, for readers without the definition. |
| `period` | ✓ | `{start, end}`. A run is counted if `run_started_at` is at or after `start` and before `end`. |
| `runs_total` | ✓ | Runs in the period to which the contract applied, with or without a record. |
| `verdicts` | ✓ | `{verified, not_achieved, unable_to_confirm}`: the number of counted records per verdict. All three are required. |
| `records_digest` | ✓ | Digest of the counted records (AD.2). |
| `records_uri` | | Where the records can be obtained. |
| `issuer` | ✓ | `{type, id}`, with type `operator`, `verifier` or `third_party`. |
| `issued_at` | ✓ | When the summary was compiled. |
| `signatures[]` | | Signatures over the summary (§AC). |

### AD.2 Rules

1. A record is counted if it has the summary's `agent_id` and `contract_id`, the summary's `agent_version` if there is one, a `run_started_at` in the period, and complies with §AA.5. Records with a `run_contract` are never counted.
2. Only the current record of a run is counted: a record that another record supersedes (§AA.6) is not. A run has at most one current record per contract.
3. The three counts add up to no more than `runs_total`. The difference is the number of runs that nobody checked, and a reader SHOULD treat it as such.
4. `period.start` is before `period.end`, and `issued_at` is not before `period.end`.
5. `records_digest` is the SHA-256, written as `sha256:` and 64 hexadecimal digits, over the RFC 8785 canonical JSON of an array that holds the digest of every counted record, sorted ascending. A record's digest is the SHA-256 over its canonical JSON without its signature fields (§AC.1).

Anyone who holds the records can recompute the counts and the digest:

```bash
python -m adef summarize-outcomes records/ --definition agent.json --contract reminders-accepted \
       --start 2026-12-01T00:00:00Z --end 2027-01-01T00:00:00Z --runs-total 31 --issuer acme-audit
python -m adef check-summary summary.json --records records/ --definition agent.json --jwks keys.json
```

Example: [`outcome-summary.json`](examples/outcome-summary.json) counts the two example records for the contract `reminders-accepted`. It is signed, and [`examples/keys/example-verifier.jwks.json`](examples/keys/example-verifier.jwks.json) holds the public key.

### AD.3 What a summary does not show

- **Completeness.** `runs_total` is the issuer's own statement. Records cannot confirm it, and an issuer who leaves out both a failed run and its record produces a summary that checks out. A count from the platform that executed the runs, or a summary issued by a party other than the operator, is stronger. `issuer.type` says which it is.
- **Truth of the records.** A summary inherits every limit of the records it counts (§AA.7).
- **The future.** It describes one period and, if `agent_version` is given, one version.

A consumer that cannot obtain the records has a signed claim, not a recomputed fact, and SHOULD weigh it by who signed it.

### AD.4 Use in other standards

An SC-014 (ACPM) profile can cite a summary in `track_record[]`, which lets observed results be compared across agents; see that specification. A summary is not a conformance claim and has no place in a conformance report (§Y).

---

## AE. Agent Skills

**v3.5.** Optional. `agent.skill_refs[]` names the Agent Skills an agent uses: packaged instructions, with optional scripts and reference files, in the `SKILL.md` format [AGENT-SKILLS]. `agent.skills[]` is unrelated to it: those are free-text tags for routing.

| Field | Req | Description |
|-------|-----|-------------|
| `id` | ✓ | The skill's name, as in the `name` field of its `SKILL.md`. Unique within the agent. |
| `uri` | ✓ | An `https` URL or a path relative to the definition, naming the skill's directory or its `SKILL.md`; or a `skill://` URI on an MCP server [MCP-SKILLS]. |
| `mcp_server` | | For a `skill://` URI: the server that serves it, as a URL or an `mcp://<server-name>` reference (§G). |
| `digest` | | `sha256:` digest of the bytes of the `SKILL.md` file. |
| `required` | | Default `true`. |

- A runtime that advertises `skill.agentskills` loads each referenced skill in the way the Agent Skills format describes: the name and description up front, the body when the skill is used.
- If `required` is true and the runtime cannot load the skill, it MUST NOT run the agent as if it had; it rejects the agent or reports the missing skill, as for an unsatisfied capability (§R).
- If `digest` is present and does not match, the runtime MUST treat the skill as unavailable.
- `digest` covers `SKILL.md` only. A skill can ship scripts, and a runtime MUST apply its own policy before executing code that came with a skill. A skill fetched from a URL is untrusted input in the same way as a tool endpoint (§L).

ADEF does not define the content of a skill and does not embed it. A definition that must be self-contained can carry short instructions in `agent.instructions` or `agent.context[]`.

---

## Z. References

### Normative references

- **[RFC 2119]** Bradner, S., "Key words for use in RFCs to Indicate Requirement Levels", BCP 14, RFC 2119, 1997.
- **[RFC 8174]** Leiba, B., "Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words", BCP 14, RFC 8174, 2017.
- **[RFC 8259]** Bray, T., Ed., "The JavaScript Object Notation (JSON) Data Interchange Format", STD 90, RFC 8259, 2017.
- **[RFC 8949]** Bormann, C. and P. Hoffman, "Concise Binary Object Representation (CBOR)", STD 94, RFC 8949, 2020.
- **[JSON-SCHEMA]** Wright, A., et al., "JSON Schema: A Media Type for Describing JSON Documents", Draft 2020-12.
- **[RFC 9535]** Gössner, S., et al., "JSONPath: Query Expressions for JSON", RFC 9535, 2024.
- **[CEL]** Google, "Common Expression Language Specification", https://github.com/google/cel-spec.

- **[RFC 8785]** Rundgren, A., et al., "JSON Canonicalization Scheme (JCS)", RFC 8785, 2020.
- **[RFC 7515]** Jones, M., Bradley, J., and N. Sakimura, "JSON Web Signature (JWS)", RFC 7515, 2015.
- **[RFC 7517]** Jones, M., "JSON Web Key (JWK)", RFC 7517, 2015.
- **[RFC 8037]** Liusvaara, I., "CFRG Elliptic Curve Diffie-Hellman (ECDH) and Signatures in JSON Object Signing and Encryption (JOSE)", RFC 8037, 2017.

### Informative references

- **[MCP]** "Model Context Protocol", revision 2026-07-28, https://modelcontextprotocol.io/specification/2026-07-28.
- **[AGENT-SPEC]** Amini, et al., "Open Agent Specification", arXiv:2510.04173, 2025, https://github.com/oracle/agent-spec.
- **[ADL]** Nederveld, T., "Agent Definition Language (ADL)", Internet-Draft, draft-nederveld-adl-02 (expired), 2026.
- **[AGENTSCHEMA]** Microsoft, "AgentSchema", https://microsoft.github.io/AgentSchema/.
- **[AGENT-FILE]** Letta, "Agent File (.af)", https://github.com/letta-ai/agent-file.
- **[BRICK]** Sharaf, S., "BRICK: Portable Definition and Composition of AI Agents", Internet-Draft, draft-sharaf-brick-agent-definition-00 (work in progress), 2026.
- **[EP-OUTCOME]** Schrock, I., "Outcome Binding for Authorized Actions and Independently Observed Effects", Internet-Draft, draft-schrock-ep-outcome-binding-00 (work in progress), 2026.
- **[DELIVERY-EVIDENCE]** Abak, A., "Evidence Requirements for Agent Control Delivery and Outcome Reconciliation", Internet-Draft, draft-abak-agent-control-delivery-evidence-02 (work in progress), 2026.
- **[AER-1]** Zambo, B., "AER-1: A Portable Execution Receipt for AI Agent Tool Calls", Internet-Draft, draft-zambo-aer1-26 (work in progress), 2026.
- **[SCITT-RECEIPT]** Toraman, T., "A SCITT Profile for AI-Agent Action Receipts", Internet-Draft, draft-noa-scitt-ai-agent-receipt-01 (work in progress), 2026.
- **[SCITT-EXECUTION]** Emirdag, P. and D. Feichtinger, "AI Agent Execution Profile of SCITT", Internet-Draft, draft-emirdag-scitt-ai-agent-execution-01 (work in progress), 2026.
- **[XAIP]** "Signed Execution Receipts for AI Agent Tool Calls (XAIP Receipts)", Internet-Draft, draft-xkumakichi-xaip-receipts-03 (work in progress), 2026.
- **[OTEL]** OpenTelemetry, "OpenTelemetry Specification", https://opentelemetry.io/docs/specs/.
- **[AGENT-SKILLS]** "Agent Skills Specification", https://agentskills.io/specification.
- **[MCP-SKILLS]** Model Context Protocol, "Skills extension" (SEP-2640), https://modelcontextprotocol.io/extensions/skills/overview.
- **[OTEL-GENAI]** OpenTelemetry, "GenAI Semantic Conventions", https://github.com/open-telemetry/semantic-conventions-genai.
- **[OPENINFERENCE]** Arize AI, "OpenInference Semantic Conventions", https://github.com/Arize-ai/openinference.
- **[APS]** Gaikwad, M., "Agent Persistent State Profile", Internet-Draft, draft-gaikwad-aps-profile-01 (work in progress), 2026.
- **[PROV-O]** W3C, "PROV-O: The PROV Ontology", W3C Recommendation, 2013.
- **[JMESPath]** "JMESPath Specification", https://jmespath.org/specification.html.
- **[JsonLogic]** "JsonLogic", https://jsonlogic.com.
- **[W3C-TRACE]** W3C, "Trace Context", W3C Recommendation, 2021.
- **[SPDX]** Linux Foundation, "SPDX License List", https://spdx.org/licenses/.

### Author / editor

Edited under the Schema Commons governance model. Contributions are licensed CC BY 4.0 (specification) and Apache 2.0 (tooling). To cite, see [CITATION.cff](CITATION.cff).

---
