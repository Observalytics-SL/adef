# SC-006 ADEF — Adopter Registry

*Versions up to 3.4 were published under the name AAIF.*

This file lists organisations and projects that have declared conformance with or use of the Agent Definition and Exchange Format (ADEF, SC-006).

Listing is **self-service and free**. Add your entry via pull request. No approval required — the list is informational, not a certification.

---

## How to register

Add a row to the table below and open a pull request. The only requirement is that you are genuinely using ADEF in some capacity (production, staging, tools, or active evaluation).

**Conformance levels** (see [SPECIFICATION.md](SPECIFICATION.md) §M):
- `Core` — validates against the schema
- `Tooled` — Core + ≥1 tool with parameters_schema
- `Portable` — Tooled + constraints + resolvable endpoints
- `Multi-agent` — Portable + orchestration declared
- `Observable` — Portable + tracing + evaluation metrics
- `Enterprise` — Observable + compliance + audit log + signature
- `Stateful` *(advanced)* — Enterprise + required capabilities + Agent State checkpoints

---

## Adopters

| Organisation / Project | Type | Conformance level | ADEF version | Use case | Since | Link |
|------------------------|------|------------------|-------------|---------|-------|------|
| SWARM (Renegadez) | Enterprise | Enterprise | 3.5.0 | Reference runtime — import/export of personas & playbooks; capability negotiation; conformance endpoint | 2026-06 | https://swarm-software.ai |
| *(your entry here)* | | | | | | |

---

## Template

Copy and fill in:

```
| Acme Corp | Enterprise | Portable | 3.5.0 | Internal agent catalogue for 12 production agents | 2027-01 | https://acme.example.com |
```

**Type options:** `Enterprise`, `Startup`, `Open source`, `Research`, `Individual`

---

## Reference implementations and tooling

If you have built a tool that reads or writes ADEF documents (converter, importer, exporter, validator), list it here:

| Tool / Library | Language | ADEF version | Description | Link |
|----------------|----------|-------------|-------------|------|
| SWARM ADEF adapter | TypeScript | 3.5.0 | Validate (ajv 2020-12) + bidirectional persona/playbook ↔ ADEF with capability negotiation and round-trip; HTTP import/export + conformance endpoint | https://swarm-software.ai |
| `adef` reference package | Python | 3.5.0 | Validate, info, convert, import, check-outcome; one-way LangGraph/CrewAI/AutoGen exporters; legacy OpenAI Assistants converter | [tools/adef/](tools/adef/) |
| `validate.py` | Python | 3.5.0 | Command-line schema validator | [tools/validate.py](tools/validate.py) |
| `test_*.py` | Python | 3.5.0 | Public conformance, registry and outcome verification suites | [tools/](tools/) |
| *(your tool here)* | | | | |

### Self-certified conformance reports

Platforms that publish a [conformance report](CONFORMANCE.md) at `/.well-known/adef-conformance.json` may link it here:

| Platform | Claimed level(s) | Direction | Report |
|----------|------------------|-----------|--------|
| SWARM 0.4.0 (Renegadez) | Enterprise (3.5.0 corpus: 52/52 valid and invalid; outcome verification not claimed) | both | https://swarm-software.ai/.well-known/adef-conformance.json |
| *(your platform here)* | | | `https://…/.well-known/adef-conformance.json` |

