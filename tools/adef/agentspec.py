"""
adef.agentspec — two-way converter between ADEF and Open Agent Specification.

Open Agent Specification ("Agent Spec", https://github.com/oracle/agent-spec)
describes agents as JSON components. This module converts a single ADEF agent
definition to an Agent Spec ``Agent`` component and back. It needs no
third-party package; `tools/test_agentspec.py` checks its output against the
`pyagentspec` library when that is installed.

What has a native field on both sides:

  ADEF                               Agent Spec
  agent.name, agent.description      name, description
  agent.instructions                 system_prompt
  agent.model                        llm_config (model, provider, URL, sampling)
  agent.tools[] function             ServerTool
  agent.tools[] http                 RemoteTool (POST, parameters as the body)
  agent.tools[] mcp with a URL       MCPTool over Streamable HTTP
  parameters_schema, output_schema   inputs, outputs

Everything else travels in the other format's extension point, so a round trip
restores it:

  - `to_agentspec` puts the source ADEF document in ``metadata["x-adef"]``.
    An Agent Spec runtime ignores it, which means it runs the agent without
    its memory, orchestration, constraints, outcome contracts and the other
    ADEF-only sections. They are listed in the result's ``unmapped``.
  - `from_agentspec` puts the source component in the root key
    ``"x-agentspec"`` when the ADEF fields alone would not reproduce it
    (toolboxes, transforms, component identifiers and so on).

On the way back, the embedded copy is used as it is only when the document was
not changed in between. If it was changed, the changed document wins for every
field it can express, and the embedded copy only supplies the rest.

Limits: one ``Agent`` component per document. Flows, swarms, manager-worker
groups and remote agents are not converted. JSON only.
"""
from __future__ import annotations

import copy
import re
import uuid
from typing import Any

AGENTSPEC_VERSION = "26.1.2"   # first version with provider fields on the base LlmConfig
ADEF_VERSION = "3.5.0"
ADEF_KEY = "x-adef"            # in Agent Spec `metadata`
AGENTSPEC_KEY = "x-agentspec"  # at the ADEF root

_NAMESPACE = uuid.UUID("5c0f6a1e-7d0b-5e52-9a57-3c1d1c3f0a06")
_UUID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$", re.IGNORECASE)
_TOOL_NAME = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_-]{0,63}$")
_PROVIDERS = {
    "openai", "anthropic", "google", "vertex_ai", "mistral", "cohere", "groq", "ollama",
    "azure_openai", "bedrock", "huggingface", "together", "fireworks", "deepseek", "xai",
    "openrouter",
}
_PARAMS = ("max_tokens", "top_p", "frequency_penalty", "presence_penalty", "stop", "seed", "extended")
_NATIVE_AGENT = {"name", "description", "instructions", "model", "tools"}
_NATIVE_MODEL = {"provider", "provider_id", "base_url", "preferred", "temperature", "params"}
_NATIVE_TOOL = {"name", "description", "protocol", "endpoint", "parameters_schema", "output_schema"}


class ConversionError(ValueError):
    """The document cannot be converted at all."""


# ── identifiers ────────────────────────────────────────────────────────────

def _agent_uuid(doc: dict[str, Any]) -> uuid.UUID:
    agent_id = doc.get("agent_id")
    if isinstance(agent_id, str) and _UUID.match(agent_id):
        return uuid.UUID(agent_id)
    return uuid.uuid5(_NAMESPACE, str(agent_id or doc["agent"]["name"]))


def _part_id(base: uuid.UUID, part: str) -> str:
    return str(uuid.uuid5(base, part))


# ── JSON Schema <-> Agent Spec properties ──────────────────────────────────

def _schema_to_props(schema: dict[str, Any]) -> list[dict[str, Any]]:
    return [{**sub, "title": name} for name, sub in schema.get("properties", {}).items()]


def _props_to_schema(props: list[dict[str, Any]]) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {p["title"]: {k: v for k, v in p.items() if k != "title"} for p in props},
    }
    required = [p["title"] for p in props if "default" not in p]
    if required:
        schema["required"] = required
    return schema


def _output_to_props(schema: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"title": "result", **schema}]


def _props_to_output(props: list[dict[str, Any]]) -> dict[str, Any]:
    if len(props) == 1:
        only = props[0]
        return {k: v for k, v in only.items() if not (k == "title" and v == "result")}
    return _props_to_schema(props)


# ── model <-> llm_config ───────────────────────────────────────────────────

def _llm_to_native(model: dict[str, Any], base: uuid.UUID) -> dict[str, Any]:
    if not model.get("preferred"):
        raise ConversionError("agent.model.preferred is needed: Agent Spec requires a model")
    provider, url = model.get("provider"), model.get("base_url")
    llm: dict[str, Any] = {"id": _part_id(base, "llm"), "name": model["preferred"], "model_id": model["preferred"]}
    if provider == "openai" and not url:
        llm = {"component_type": "OpenAiConfig", **llm}
    elif provider == "ollama" and url:
        llm = {"component_type": "OllamaConfig", **llm, "url": url}
    else:
        llm = {"component_type": "LlmConfig", **llm}
        api_provider = model.get("provider_id") if provider == "custom" else provider
        if api_provider:
            llm["api_provider"] = api_provider
        if url:
            llm["url"] = url
    generation = dict(model.get("params", {}))
    if "temperature" in model:
        generation["temperature"] = model["temperature"]
    if generation:
        llm["default_generation_parameters"] = generation
    return llm


def _llm_from_native(llm: dict[str, Any]) -> dict[str, Any]:
    kind, api = llm.get("component_type"), llm.get("api_provider")
    fixed = {
        "OpenAiConfig": ("openai", None),
        "OllamaConfig": ("ollama", None),
        "GeminiConfig": ("google", None),
        "VllmConfig": ("custom", "vllm"),
        "OciGenAiConfig": ("custom", "oci"),
        "OpenAiCompatibleConfig": ("custom", api or "openai-compatible"),
    }
    if kind in fixed:
        provider, provider_id = fixed[kind]
    elif api in _PROVIDERS:
        provider, provider_id = api, None
    else:
        provider, provider_id = "custom", api or llm.get("provider") or "unspecified"
    model: dict[str, Any] = {"provider": provider}
    if provider_id:
        model["provider_id"] = provider_id
    if llm.get("url"):
        model["base_url"] = llm["url"]
    model["preferred"] = llm["model_id"]
    generation = llm.get("default_generation_parameters") or {}
    if isinstance(generation.get("temperature"), (int, float)):
        model["temperature"] = generation["temperature"]
    params = {k: generation[k] for k in _PARAMS if generation.get(k) is not None}
    if params:
        model["params"] = params
    return model


# ── tools ──────────────────────────────────────────────────────────────────

def _is_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def _tool_to_native(tool: dict[str, Any], base: uuid.UUID, warnings: list[str]) -> dict[str, Any]:
    name, protocol, endpoint = tool["name"], tool.get("protocol", "function"), tool.get("endpoint")
    comp: dict[str, Any] = {
        "component_type": "ServerTool",
        "id": _part_id(base, f"tool:{name}"),
        "name": name,
        "description": tool.get("description", ""),
    }
    if "parameters_schema" in tool:
        comp["inputs"] = _schema_to_props(tool["parameters_schema"])
    if "output_schema" in tool:
        comp["outputs"] = _output_to_props(tool["output_schema"])
    if protocol == "http" and _is_url(endpoint):
        comp["component_type"] = "RemoteTool"
        comp["url"] = endpoint
        comp["http_method"] = "POST"
        comp["data"] = {p["title"]: "{{" + p["title"] + "}}" for p in comp.get("inputs", [])}
    elif protocol == "mcp" and _is_url(endpoint):
        comp["component_type"] = "MCPTool"
        comp["client_transport"] = {
            "component_type": "StreamableHTTPTransport",
            "id": _part_id(base, f"transport:{name}"),
            "name": f"{name}-transport",
            "url": endpoint,
        }
    elif protocol != "function":
        warnings.append(
            f"tool '{name}' ({protocol}, {endpoint or 'no endpoint'}) has no Agent Spec counterpart; "
            "exported as a ServerTool that the runtime must implement"
        )
    return comp


def _tool_name(name: str) -> str:
    if _TOOL_NAME.match(name):
        return name
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", name)[:64] or "_"
    return cleaned if re.match(r"[a-zA-Z_]", cleaned) else ("_" + cleaned)[:64]


def _tool_from_native(comp: dict[str, Any]) -> dict[str, Any]:
    kind = comp.get("component_type")
    tool: dict[str, Any] = {
        "name": _tool_name(comp["name"]),
        "description": comp.get("description") or comp["name"],
        "protocol": "function",
    }
    if kind == "RemoteTool":
        tool["protocol"] = "http"
        tool["endpoint"] = comp["url"]
    elif kind == "MCPTool":
        transport = comp.get("client_transport") or {}
        tool["protocol"] = "mcp"
        tool["endpoint"] = transport.get("url") or "mcp://" + _tool_name(transport.get("name") or comp["name"])
    if comp.get("inputs"):
        tool["parameters_schema"] = _props_to_schema(comp["inputs"])
    if comp.get("outputs"):
        tool["output_schema"] = _props_to_output(comp["outputs"])
    return tool


# ── whole documents, native fields only ────────────────────────────────────

def _to_native(doc: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    agent = doc.get("agent") or {}
    if not agent.get("model"):
        raise ConversionError("agent.model is needed: Agent Spec requires a model")
    base = _agent_uuid(doc)
    comp: dict[str, Any] = {"component_type": "Agent", "id": str(base), "name": agent["name"]}
    if agent.get("description"):
        comp["description"] = agent["description"]
    comp["metadata"] = {}
    comp["llm_config"] = _llm_to_native(agent["model"], base)
    comp["system_prompt"] = agent.get("instructions") or agent["goal"]
    if "{{" in comp["system_prompt"]:
        warnings.append("the instructions contain '{{': Agent Spec reads '{{name}}' as an input placeholder")
    if agent.get("tools"):
        comp["tools"] = [_tool_to_native(tool, base, warnings) for tool in agent["tools"]]
    comp["agentspec_version"] = AGENTSPEC_VERSION
    return comp


def _from_native(comp: dict[str, Any]) -> dict[str, Any]:
    name = comp["name"]
    agent: dict[str, Any] = {"name": name}
    if comp.get("description"):
        agent["description"] = comp["description"]
    agent["goal"] = comp.get("description") or f"Imported from the Agent Spec agent '{name}'."
    if comp.get("system_prompt"):
        agent["instructions"] = comp["system_prompt"]
    agent["model"] = _llm_from_native(comp["llm_config"])
    if comp.get("tools"):
        agent["tools"] = [_tool_from_native(tool) for tool in comp["tools"]]
    doc: dict[str, Any] = {"sc_standard": "SC-006", "sc_version": ADEF_VERSION}
    if isinstance(comp.get("id"), str) and _UUID.match(comp["id"]):
        doc["agent_id"] = comp["id"].lower()
    doc["agent"] = agent
    return doc


def _resolve(comp: dict[str, Any]) -> dict[str, Any]:
    """Inline `$component_ref` references, which Agent Spec uses for shared components."""
    referenced = comp.get("$referenced_components") or {}

    def walk(node: Any, seen: tuple[str, ...]) -> Any:
        if isinstance(node, dict):
            ref = node.get("$component_ref")
            if isinstance(ref, str):
                if ref not in referenced or ref in seen:
                    raise ConversionError(f"unresolved component reference '{ref}'")
                return walk(referenced[ref], seen + (ref,))
            return {k: walk(v, seen) for k, v in node.items() if k != "$referenced_components"}
        if isinstance(node, list):
            return [walk(item, seen) for item in node]
        return node

    return walk(comp, ())


def _without_carry(comp: dict[str, Any]) -> dict[str, Any]:
    if ADEF_KEY not in (comp.get("metadata") or {}):
        return comp
    return {**comp, "metadata": {k: v for k, v in comp["metadata"].items() if k != ADEF_KEY}}


# ── merging a changed document with the embedded copy ──────────────────────

def _merge_adef(doc: dict[str, Any], carried: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    """`doc` comes from a changed component; `carried` supplies what Agent Spec cannot express."""
    merged = {k: copy.deepcopy(v) for k, v in carried.items() if k not in ("agent", "agent_id", "provenance")}
    if "provenance" in carried:
        warnings.append("provenance was dropped: the component changed after it was exported")
    if "agent_id" in doc:
        merged["agent_id"] = doc["agent_id"]
    old, new = carried.get("agent") or {}, doc["agent"]
    agent = {k: copy.deepcopy(v) for k, v in old.items() if k not in _NATIVE_AGENT}
    agent.update(new)
    if "goal" in old:
        agent["goal"] = old["goal"]
    if "instructions" not in old and new.get("instructions") == old.get("goal"):
        agent.pop("instructions", None)
    old_model = old.get("model") or {}
    for key, value in old_model.items():
        if key not in _NATIVE_MODEL:
            agent["model"][key] = copy.deepcopy(value)
    by_name = {t.get("name"): t for t in old.get("tools", [])}
    probe: list[str] = []
    for tool in agent.get("tools", []):
        before = by_name.get(tool["name"])
        if not before:
            continue
        for key, value in before.items():
            if key not in _NATIVE_TOOL:
                tool[key] = copy.deepcopy(value)
        # The carried wording is kept where the changed tool still means the same thing.
        same = _tool_from_native(_tool_to_native(before, _NAMESPACE, probe))
        for key in ("protocol", "endpoint", "parameters_schema", "output_schema"):
            if same.get(key) == tool.get(key):
                if key in before:
                    tool[key] = copy.deepcopy(before[key])
                else:
                    tool.pop(key, None)
    merged["agent"] = {k: agent[k] for k in [*old, *agent] if k in agent}
    return merged


def _merge_agentspec(comp: dict[str, Any], prior: dict[str, Any]) -> dict[str, Any]:
    """`comp` comes from a changed ADEF document; `prior` supplies what ADEF cannot express."""
    merged = {k: copy.deepcopy(v) for k, v in prior.items()
              if k not in ("name", "description", "system_prompt", "llm_config", "tools")}
    merged.update({k: v for k, v in comp.items() if k not in ("id", "metadata", "agentspec_version")})
    merged.setdefault("id", comp["id"])
    merged.setdefault("metadata", {})
    versions = [v for v in (prior.get("agentspec_version"), AGENTSPEC_VERSION) if isinstance(v, str)]
    merged["agentspec_version"] = max(versions, key=lambda v: [int(n) for n in re.findall(r"\d+", v)])

    def fill(new: dict[str, Any], old: dict[str, Any], expressible: dict[str, Any]) -> dict[str, Any]:
        """Start from the earlier component, then apply everything ADEF can express."""
        out = copy.deepcopy(old)
        for key, empty in expressible.items():
            if key in new:
                out[key] = new[key]
            elif key in out:
                out[key] = copy.deepcopy(empty)
        return out

    if "description" not in comp and "description" in prior:
        merged["description"] = None

    old_llm, new_llm = prior.get("llm_config") or {}, merged["llm_config"]
    if old_llm.get("model_id"):
        before, after = _llm_from_native(old_llm), _llm_from_native(new_llm)
        if all(before.get(k) == after.get(k) for k in ("provider", "provider_id", "base_url")):
            generation = {k: v for k, v in (old_llm.get("default_generation_parameters") or {}).items()
                          if k not in _PARAMS and k != "temperature"}
            generation.update(new_llm.get("default_generation_parameters", {}))
            new_llm = {**new_llm, "default_generation_parameters": generation or None}
            merged["llm_config"] = fill(new_llm, old_llm, {"model_id": None, "default_generation_parameters": None})

    by_name = {_tool_name(t["name"]): t for t in prior.get("tools", []) if isinstance(t.get("name"), str)}
    tools = []
    for tool in merged.get("tools", []):
        old = by_name.get(tool["name"])
        if old and all(_tool_from_native(old).get(k) == _tool_from_native(tool).get(k)
                       for k in ("protocol", "endpoint")):
            tool = fill(tool, old, {"description": None, "inputs": [], "outputs": []})
        tools.append(tool)
    if tools or "tools" in prior:
        merged["tools"] = tools
    return merged


# ── public functions ───────────────────────────────────────────────────────

def _import(component: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    if not isinstance(component, dict) or component.get("component_type") != "Agent":
        kind = component.get("component_type") if isinstance(component, dict) else type(component).__name__
        raise ConversionError(f"only an Agent component can be converted, not '{kind}'")
    comp = _resolve(component)
    for key in ("name", "llm_config"):
        if not comp.get(key):
            raise ConversionError(f"the Agent component has no '{key}'")
    if not (comp["llm_config"] or {}).get("model_id"):
        raise ConversionError("llm_config has no 'model_id'")
    carried = (comp.get("metadata") or {}).get(ADEF_KEY)
    bare = _without_carry(comp)
    doc = _from_native(bare)
    if not isinstance(carried, dict) or not isinstance(carried.get("agent"), dict):
        return doc
    try:
        unchanged = _to_native(carried, []) == bare
    except (ConversionError, KeyError, TypeError):
        unchanged = False
    if unchanged:
        return copy.deepcopy(carried)
    warnings.append("the component changed after it was exported from ADEF; its fields were used "
                    "and only the ADEF-only sections were taken from the embedded copy")
    return _merge_adef(doc, carried, warnings)


def from_agentspec(component: dict[str, Any], carry: bool = True,
                   warnings: list[str] | None = None) -> dict[str, Any]:
    """
    Convert an Agent Spec ``Agent`` component (a parsed JSON object) to an ADEF
    agent definition.

    With ``carry`` (the default) the component is kept under ``"x-agentspec"``
    when the ADEF fields alone would not reproduce it, so that `to_agentspec`
    can restore it. Notes are appended to ``warnings`` when a list is given.
    """
    notes = warnings if warnings is not None else []
    doc = _import(component, notes)
    if carry:
        try:
            reproduced = _export(doc, None, [], True) == component
        except ConversionError:
            reproduced = False
        if not reproduced:
            doc[AGENTSPEC_KEY] = copy.deepcopy(component)
    return doc


def _export(doc: dict[str, Any], prior: Any, warnings: list[str], carry: bool) -> dict[str, Any]:
    if isinstance(prior, dict) and prior.get("component_type") == "Agent":
        try:
            if _import(prior, []) == doc:
                return copy.deepcopy(prior)
            prior_plain = _without_carry(_resolve(prior))
        except (ConversionError, KeyError, TypeError):
            prior_plain = None
    else:
        prior_plain = None
    config = _to_native(doc, warnings)
    if prior_plain is not None:
        warnings.append("the document changed after it was imported from Agent Spec; its fields were used "
                        "and only the Agent Spec-only parts were taken from the embedded copy")
        config = _merge_agentspec(config, prior_plain)
    if carry and _from_native(config) != doc:
        config["metadata"] = {**config.get("metadata", {}), ADEF_KEY: copy.deepcopy(doc)}
    return config


def to_agentspec(data: dict[str, Any], carry: bool = True) -> dict[str, Any]:
    """
    Convert an ADEF agent definition to an Agent Spec ``Agent`` component.

    Returns ``{"config", "unmapped", "warnings"}`` like the other converters.
    ``unmapped`` lists what an Agent Spec runtime will not act on. With
    ``carry`` (the default) those parts still travel in ``metadata["x-adef"]``
    and `from_agentspec` restores them.
    """
    if not isinstance(data.get("agent"), dict) or not data["agent"].get("name") or not data["agent"].get("goal"):
        raise ConversionError("not an ADEF agent definition: agent.name and agent.goal are required")
    doc = {k: v for k, v in data.items() if k != AGENTSPEC_KEY}
    warnings: list[str] = []
    config = _export(doc, data.get(AGENTSPEC_KEY), warnings, carry)

    agent = doc["agent"]
    unmapped: dict[str, Any] = {k: v for k, v in agent.items() if k not in _NATIVE_AGENT and k != "goal"}
    unmapped.update({f"model.{k}": v for k, v in agent.get("model", {}).items() if k not in _NATIVE_MODEL})
    for tool in agent.get("tools", []):
        extra = {k: v for k, v in tool.items() if k not in _NATIVE_TOOL}
        if extra:
            unmapped[f"tools.{tool['name']}"] = extra
        optional = [name for name, sub in tool.get("parameters_schema", {}).get("properties", {}).items()
                    if name not in tool["parameters_schema"].get("required", []) and "default" not in sub]
        if optional:
            warnings.append(f"tool '{tool['name']}': Agent Spec treats a parameter without a default as "
                            f"required ({', '.join(optional)})")
    if not carry and unmapped:
        warnings.append("carry is off: the unmapped parts are not in the output")
    return {"config": config, "unmapped": unmapped, "warnings": warnings}
