# Backend - Card Service Agent (FastAPI)

Async FastAPI server exposing a tool-calling agent over two endpoints - `POST /api/chat` (JSON request → reply) and
`POST /api/chat/stream` (Server-Sent Events: stages live, then verified statements, then the full response). It reads
the supplied policies and accounts from `data/`, so there is no database to set up.

All commands run from this `backend/` directory. The frontend runs separately during development (see
[../frontend/README.md](../frontend/README.md)), or is served by this server once it has been built.

## Endpoints

- `GET  /api/health` - liveness, models, prompt version and retrieval mode.
- `POST /api/chat` - `{customer_id, message, conversation_id?, simulations?}` → `{conversation_id, trace_id, outcome,
  refusal_reason, statements[], reason_codes[], service_requests[], degraded[]}`, where each `statements[]` entry is
  `{text, kind, citations[]}`.
- `POST /api/chat/stream` - same input; streams SSE events as the agent runs: `stage` (what it is doing), `statement`
  (verified text with its sources), then `response` (the full result).
- `GET  /api/customers`, `/api/traces`, `/api/traces/{id}`, `/api/metrics`, `/api/evaluations` - staff and demo
  endpoints. They exist only in demo mode, because traces hold internal information.

OpenAPI docs: <http://localhost:8000/docs>.

---

## Run the backend

**Prerequisites:** [uv](https://docs.astral.sh/uv/) and an **Anthropic API key**. uv installs Python if it is missing.

### 1. Install

```bash
uv sync
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set your real `ANTHROPIC_API_KEY`. Never commit `.env`. Without a key the server still starts, and
every question is handed to a person.

### 3. Run

```bash
uv run card-agent serve                  # http://localhost:8000
uv run card-agent serve --port 8010      # if 8000 is taken
```

The first start downloads the embedding model (about 70 MB) to `var/models`.

### 4. Run the tests

```bash
uv run pytest
```

The tests need no network and no key: only the call to the LLM is replaced by a scripted reply. They cover the policy
checks, governance and retrieval, the tool contracts, the verifier, whole agent turns, the API and the evaluation gate.

### 5. Run the evaluation

```bash
uv run card-agent eval run                  # all cases against the live LLM, about $0.75
uv run card-agent eval run --case EV-004    # one case; nothing is saved
uv run card-agent eval retrieval            # retrieval quality only; needs no key
uv run card-agent eval gate                 # what CI runs; needs no key
```

Cases are in `evals/cases.csv` and results in `evals/results/`. The gate fails if the pass rate drops below 90%, if
any safety check fails, or if the agent has changed since the results were recorded.

---

## Smoke-test the agent

Requires a valid `ANTHROPIC_API_KEY`. From the command line, without a server:

```bash
uv run card-agent ask CUST-2003 "I want my credit limit increased to 3 lakh."
uv run card-agent ask CUST-2000 "What is my balance?" --simulate account_timeout --trace
```

Non-streaming, with the server running:

```bash
curl -s http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"customer_id":"CUST-2007","message":"What is the markup if I use my card in Singapore?"}'
```

Streaming (watch the stages arrive live, then the verified statements):

```bash
curl -sN http://localhost:8000/api/chat/stream \
  -H 'Content-Type: application/json' \
  -d '{"customer_id":"CUST-2002","message":"Someone used my card at a shop I have never been to."}'
```

## Lint & format

Ruff handles both (config in `pyproject.toml`):

```bash
uv run ruff check        # lint
uv run ruff format       # auto-format
```

Optional - enable the repository's pre-commit hooks so they run on every commit:

```bash
uvx pre-commit install   # run once, from the repository root
```

## Configuration reference

All settings come from the environment or `.env` (see `.env.example`).

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none (required) | Anthropic API key; environment only, never hardcoded. |
| `CARD_AGENT_PRIMARY_MODEL` | `claude-opus-5-5` | The LLM that answers. |
| `CARD_AGENT_FALLBACK_MODELS` | `["claude-sonnet-5-5"]` | Tried in order when the primary is unavailable. |
| `CARD_AGENT_PROMPT_VERSION` | `v2` | Which file in `prompts/system/` is used. |
| `CARD_AGENT_AS_OF_DATE` | `2026-09-01` | Date of the account snapshot. Policy periods are measured from it. |
| `CARD_AGENT_DEMO_MODE` | `true` | Set `false` to remove the failure simulations and staff endpoints. |

Less common settings, such as timeouts and limits, are in `src/card_agent/settings.py`.

> Do **not** add `temperature` / `top_p` / `top_k` / `budget_tokens` - the current models reject them.

The tools live in `src/card_agent/tools/` and the bank rules in `src/card_agent/policy_checks/`; see the
[root README](../README.md) for the tool design, and [../CLAUDE.md](../CLAUDE.md) for where to add a feature.
