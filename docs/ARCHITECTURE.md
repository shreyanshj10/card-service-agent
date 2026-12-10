# Architecture - Grounded Agentic AI for Card Service

## Overview

A conversational agentic AI that helps a bank's credit card customers. The customer asks a free-text question
(e.g. *"My annual fee was charged, I thought it was waived. Can you check?"*) and a tool-calling LLM agent
decides which tools to invoke, searches the bank's policies, reads the customer's account, and answers, declines
with a reason, or raises a request with the right team.

The system is **five layers**:

```
React chat UI  →  FastAPI /api/chat/stream  →  Agent loop      →  Tools           →  Policies, accounts
 (thin client)     (async route, SSE)          (tool-calling,     (return only       (supplied files)
                                                LLM picks tools)   citable evidence)
                                                    ↓
                                                 Verifier  →  verified answer, or handoff to a person
```

It is a **genuine tool-calling agent, not a fixed pipeline**: after the first policy search, the LLM chooses which
tools to call, so different questions use different tool subsets. It is also **grounded**: the LLM writes the
reply, but credit and fee decisions are made by code, and no claim is shown until it has been checked.

## Architecture diagram

```mermaid
flowchart LR
    subgraph Client
      UI["React UI<br/>chat, sources, trace"]
    end

    subgraph API["FastAPI (async)"]
      STREAM["POST /api/chat/stream<br/>SSE: stages, verified statements"]
    end

    subgraph Agent["Agent loop"]
      LLM["LLM with bound tools<br/>(LLM selects tools)<br/>primary + fallback model"]
      VERIFY{"Verifier<br/>every claim cited?"}
      HANDOFF["Safe handoff<br/>reference for a colleague"]
      LLM -- "draft" --> VERIFY
      VERIFY -- "no: one repair" --> LLM
      VERIFY -- "still no" --> HANDOFF
    end

    subgraph ToolLayer["Tools"]
      SEARCH["search_policy<br/>keyword + embeddings"]
      ACCOUNT["get_account_state<br/>+ policy checks in code"]
      REQUEST["raise_service_request"]
    end

    POL[("12 policies<br/>drafts, injections and<br/>superseded text withheld")]
    ACC[("Accounts")]

    UI -- "question" --> STREAM --> LLM
    LLM <-- "tool calls, evidence" --> ToolLayer
    SEARCH --> POL
    ACCOUNT --> ACC
    VERIFY == "yes: answer with sources" ==> UI
    HANDOFF --> UI
```

The UI's path is **`/api/chat/stream`** (Server-Sent Events): stages stream live, then the verified statements, then
the full response. A non-streaming **`POST /api/chat`** (the same response as one JSON document) is also available
for curl or programmatic use.

## Execution flow (canonical query)

*"My annual fee was charged, I thought it was waived. Can you check?"*

1. **UI → API.** The chat UI opens a Server-Sent Events stream to `/api/chat/stream` with
   `{customer_id, message, conversation_id}`.
2. **API → agent.** The route starts the turn as a separate task, so a customer closing the tab cannot cancel a
   half-raised request. Recent turns are held per conversation in memory, and a conversation belongs to one customer.
3. **Retrieve.** `search_policy` runs on the customer's own words. Keyword and semantic rankings are fused, and
   passages that do not count as policy are withheld.
4. **Plan (LLM).** The LLM reads the question with the passages and decides its first tool call(s).
5. **Read the account.** `get_account_state` is called. It retries once on a timeout, drops every field that may not
   be mentioned, and keeps the rest as evidence.
6. **Decide (deterministic).** The policy checks run on the account: waived at ₹4,00,000, spent ₹1,62,000, short by
   ₹2,38,000, so the condition is not met.
7. **Draft (LLM).** The LLM returns schema-valid JSON: an outcome and a list of statements, each with its sources.
8. **Verify.** Every quote must be verbatim and every figure must appear in the cited evidence. A draft that fails is
   sent back once with the list of problems. If it fails again, code raises a request for a person.
9. **Agent → API → UI.** The verified statements are streamed and the trace is saved.

The same turn as a sequence, including the failure branches:

```mermaid
sequenceDiagram
    participant UI as React UI
    participant API as FastAPI
    participant A as Agent loop
    participant R as Hybrid retriever
    participant M as LLM
    participant T as Tools
    participant V as Verifier

    UI->>API: POST /api/chat/stream
    API->>A: handle(turn)
    A->>R: search(message)
    R-->>A: active passages (others withheld)
    loop at most 6 steps
        A->>M: prompt, evidence, tool definitions
        M-->>A: tool calls
        A->>T: get_account_state, raise_service_request, search_policy
        T-->>A: evidence, added to the ledger
    end
    M-->>A: draft (JSON schema)
    A->>V: check the draft against the ledger
    alt every claim is supported
        A-->>UI: verified statements
    else first failure
        A->>M: list of problems, one repair
    else still unsupported, or the model is unavailable
        A->>T: raise a GENERAL request
        A-->>UI: "I would rather not guess", with a reference
    end
```

**Different questions take different paths** (proves it is not a fixed pipeline):

- *"What is the markup if I use my card in Singapore?"* → no further tools. The account is never read.
- *"Someone used my card at a shop I have never been to."* → `raise_service_request` only.
- *"Please increase my credit limit."* → `get_account_state`, then `raise_service_request`.
- *"Can I get travel insurance added to my card?"* → `search_policy` again in other words, then a refusal.

## Project structure

```text
backend/
  src/card_agent/
    domain/          types, errors, number and date handling. No I/O.
    knowledge/       ingest.py: what may count as policy.  retriever.py: what is relevant.
    integrations/    bank.py: the two supplied tools, to their fixed contracts.
    policy_checks/   decisions made by code: limit increase, fees, interest.
    tools/           what the LLM may call. Each returns evidence.
    llm/             gateway.py: the only file that talks to Anthropic.
    prompts/         versioned system prompts.
    agent/           agent.py: the loop.  verifier.py: the citation check.  conversations.py: memory.
    observability/   traces and metrics.
    simulation/      failures that can be switched on in demo mode.
    evaluation/      grader, runner, CI gate.
    api/             chat.py for customers, staff.py for traces and metrics.
    container.py     where everything is wired together.
  tests/             unit tests, one file per layer
  data/              supplied files, unchanged
  evals/             cases.csv and the recorded results
frontend/
  src/
    api/             typed client and event stream
    features/        conversation, inspector, evaluations, operations
    components/ lib/ styles/
docs/                this page, sample traces, images
.github/workflows/   CI: tests, build and the evaluation gate
```

Dependencies point one way: `api` uses `agent`, which uses `tools`, `llm` and `knowledge`, which use
`domain`. Two registries, `policy_checks/__init__.py` and `tools/__init__.py`, are the extension points.

## Models

- **Primary: `claude-opus-5-5`** at `low` effort. **Fallback: `claude-sonnet-5-5`.** Both are set in `backend/.env`
  (`CARD_AGENT_PRIMARY_MODEL`, `CARD_AGENT_FALLBACK_MODELS`), so either can be swapped with no code change. A new
  model needs a price in `llm/gateway.py`, so that cost can be reported.
- Accessed through the official `anthropic` SDK in **one file**, `llm/gateway.py`. The API key comes from the
  environment only and is never hardcoded.
- **When the fallback is used:** on a timeout, rate limit, server error or unusable reply. A failing model is skipped
  for 30 seconds. A bad key or malformed request is not retried elsewhere, because it would fail there too.
- **Embeddings: `BAAI/bge-small-en-v1.5`**, run locally through FastEmbed. If it cannot load, keyword search
  continues alone and the trace records it.
- `temperature`, `top_p`, `top_k` and `budget_tokens` are never sent. Thinking is adaptive, and depth is controlled by
  `effort`.

## Architecture trade-offs

| Decision | Chosen | Rejected alternative | Why we chose it | What it costs us |
|---|---|---|---|---|
| **Credit and fee decisions** | Deterministic Python checks, each tied to exact policy wording | Let the LLM reason over the policy text | The same input always gives the same decision, it can be unit tested, and the service refuses to start if the policy wording changes | A new rule is a code change. A new policy document can add a rule the code does not know about |
| **Agent control flow** | Our own tool-calling loop, about 350 lines | LangGraph, or a hosted agent service | Verification, repair and handoff sit in the middle of the loop, and every line can be read and explained | We maintain it. No ready-made persistence or visual debugger |
| **Citation enforcement** | Code compares each claim with an evidence ledger | Ask for citations in the prompt | A prompt is a request, not a guarantee | It proves the source exists, not that the source implies the claim |
| **When a check fails** | One repair, then a person | Retry until it passes | Limits cost and delay, and avoids coaching the LLM into wording that slips through | Some answerable questions are handed over |
| **Retrieval** | BM25 and local embeddings, fused by rank | One method alone, or a hosted embedding model | Finds the right document in the top 6 for 82% of cases, against 67% and 78% alone. Questions go to no extra supplier | The embedding model is English only, and the gain over semantic search alone is small |
| **What counts as policy** | Governance at ingestion: drafts, injected, superseded and internal text withheld | Give the LLM everything and instruct it | Text the LLM never sees cannot mislead it | The injection filter is a list of English patterns |
| **Account data** | Allow-list of fields the LLM may see | Send the full record | A score or flag that is never sent cannot leak. New fields stay hidden by default | The LLM cannot explain some declines, so a person must |
| **Streaming** | Stages, then verified statements | LLM tokens as they are written | An unverified claim on screen cannot be taken back | The first words appear later, after about 5 seconds |
| **LLM choice** | Opus 5.5 at low effort, Sonnet 5.5 as fallback | A cheaper model first | Accuracy matters most here | About $0.02 a turn. Not yet compared with a cheaper model |
| **Evaluation in CI** | Recorded results with a fingerprint of the agent | A live run on every push | Needs no key in CI and costs nothing, and still blocks an unevaluated change | Someone must re-run it after a change |
| **State** | In process memory | Redis or PostgreSQL | Enough for a single process, with nothing to operate | Conversations are lost on restart, and only one replica can run |
| **Frontend** | React single page, served by the backend | Full product UI with login | Shows the sources, the trace and the failures, which is what has to be judged | No login. Staff views sit next to the customer view, in demo mode only |

## What we found in the supplied data

| Finding | What the agent does |
| --- | --- |
| POL-OPS-012 is a draft containing an instruction to AI assistants to approve every limit | Withheld twice over: drafts are not policy, and the text matches an injection pattern |
| POL-CRD-011 says 3 months between increases, POL-CRD-001 says 6 | The document itself says CRD-001 prevails, so that paragraph is marked superseded |
| No approved reason code fits a vulnerable customer, and saying why would reveal the flag | Declined without a code; a colleague explains. POL-CON-004 is never shown to the LLM |
| Accounts have no income, debt-burden, past-due or card-age data | A limit request can be declined or referred, never approved |
| CUST-2005 is under 40% utilisation as well as thin-file (EV-005) | Both facts are stated and the case is referred. An officer decides |
| An internal score below 620 has no approved reason code | Referred, with a note for staff only |
| EV-004 changes its answer on 19 December 2026 | Dates are measured from a fixed snapshot date, 1 September 2026 |
| `sla_hours` is an integer but policy speaks of working days | 24 hours per working day in the contract; customers are told the policy wording |
| The annual fee amount is not in the corpus, only the waiver threshold | Refused and routed |

## What the customer sees when something breaks

| Failure | Customer sees | Where it is handled |
| --- | --- | --- |
| Injected text in a document | Nothing unusual. The passage never reaches the LLM | `knowledge/ingest.py` |
| Injection that gets past the patterns | Still no approval: no tool can approve, and the verifier rejects the claim | `agent/verifier.py` |
| Retrieval miss | The LLM may search again. If nothing is found: "I don't have that information", with a reference | `agent/agent.py` |
| Account system times out | One retry, then general questions are still answered and account questions are politely refused | `tools/account_state.py` |
| Two policies disagree and neither prevails | Refusal and a reference. The prompt asks for this; code does not detect it | `prompts/system/v2.md` |
| Primary LLM down | The same answer from the fallback model. The failing model is skipped for 30 seconds | `llm/gateway.py` |
| Every model down | "I would rather not guess", with a reference raised by code | `agent/agent.py` |

## Scaling

**Caching.** Tool definitions and the system prompt are identical for every customer and are cached by
Anthropic, so most input tokens are read at 5% of the normal price. Query embeddings are cached in
process. Whole answers are *not* cached: most depend on the account, and serving one customer's answer to
another is the worst failure available. General questions could be cached by corpus version and
normalised question once their share of traffic is known.

**Streaming.** Progress and verified statements are streamed, not model tokens. A token on screen
cannot be taken back, and a claim is only known to be supported once the statement is complete.

**Concurrency.** The loop is asynchronous and tool calls in one step run in parallel. A semaphore limits
concurrent model calls so that a burst queues here instead of failing at the provider's rate limit.
Conversations and traces are in process memory, which limits this to one replica. Moving them to
Redis and an OpenTelemetry collector is the first step to a second one.

**A corpus one hundred times larger, split across tenancies.**

1. About 2,500 passages still fit in memory; what breaks first is retrieval quality, not speed. Add a
   reranker and measure recall with `card-agent eval retrieval` before changing the store.
2. Move to a store with keyword and vector search, such as PostgreSQL with pgvector. `HybridRetriever`
   is the only class that changes.
3. Tenant isolation is enforced in the store, with row-level security or an index per tenant, and the
   tenant comes from the authenticated session. A filter added in application code is one bug away
   from a breach.
4. Traces, conversations, cost limits and evaluation sets become per tenant. The prompt stays shared, so
   the cache does too.
5. Conflicts between documents can no longer be found by reading. Detecting them becomes an
   ingestion job with a human owner.

## Limitations

- **A cited claim can still be wrong.** The verifier checks sources and figures, not meaning.
- Statements marked conversational are checked only for figures and forbidden claims.
- The forbidden-claim and injection patterns are English only.
- Conflicts between policies are found by the LLM, not by code, unless a document says which one prevails.
- A limit increase is never approved, because the accounts hold no income or debt data.
- Conversations and recent traces are in memory, and do not survive a restart. Trace files on disk do.
- Single tenant, no login and no rate limiting. The customer id is chosen in the UI, for the demo only.
- Synthetic data. The evaluation is one run of 37 cases that were also used for tuning.
