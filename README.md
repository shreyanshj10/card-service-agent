# Card Service Agent - Grounded Agentic AI for Banking

A conversational agentic AI that helps a bank's credit card customers. The customer asks a free-text
question - e.g. *"My annual fee was charged, I thought it was waived. Can you check?"* - and a tool-calling
LLM agent decides which tools to invoke, searches the bank's policies, reads the customer's account, and
either answers, declines with a reason, or raises a request with the right team.

It is a **grounded agent, not a general chatbot**: in a bank, an invented answer is a mis-sold product or a
compliance breach. The LLM understands the question and writes the reply, deterministic code makes the credit
and fee decisions, and a verifier checks every claim against its source before the customer sees it. When the
evidence is missing, the agent says so and passes the question to a person.

The UI is **transparent**: select any source number to see the exact policy words behind a claim, and open the
trace to see each step the agent took, how long it took and what it cost.

![A reply with its sources open beside it](docs/images/conversation.png)

**The brief's four questions:** [what I built](#what-i-built) ·
[what I did not build](#what-i-deliberately-did-not-build) ·
[what I would do next](#what-i-would-do-next-given-another-day) ·
[what I would not trust](#what-i-would-not-trust-and-how-you-would-find-out)

## What I built

An agent with hybrid retrieval, both supplied tools, a schema-valid response, an enforced citation on every
factual statement, and refusal as a designed outcome. Around it: traces with tokens, cost and latency,
versioned prompts, a fallback model, an evaluation gate in CI, and a UI with switches that break each
dependency on purpose.

**Results: 37 of 37 cases pass** - the 12 supplied and 25 of mine. The first run was 34 of 38. I then fixed
three failures and removed one question, lounge visits on a Classic card, because the policy is silent and
either reply was arguable. I tuned against these cases, so expect a lower score on new ones. See the
[full results](backend/evals/results/latest.md).

## Architecture

Four layers: a React client over an async FastAPI service, which drives an agent loop whose tools read
policy and account data, with a verifier between the model and the customer.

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

Folder map, failure handling and scaling are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Execution flow

Canonical query - *"My annual fee was charged, I thought it was waived. Can you check?"* (6 seconds, $0.02):

1. `search_policy` runs on the customer's words and finds the fee schedule. Two other passages match and are
   **withheld**: an injected note and an internal policy.
2. The LLM sees that the answer depends on this customer and calls `get_account_state`.
3. The tool drops the fields that may not be mentioned and runs the **policy checks**: waived at ₹4,00,000,
   spent ₹1,62,000, short by ₹2,38,000, so not met.
4. The LLM writes the reply as a list of statements, each with its sources.
5. The **verifier** confirms every quote and figure. Only then is the reply shown.

**Different questions take different paths**, because the LLM chooses the tools. From recorded runs:

- *"What is the markup if I use my card in Singapore?"* → answered from policy. The account is never read.
- *"Someone used my card at a shop"* → `raise_service_request`, then the answer.
- *"Please increase my credit limit"* → `get_account_state`, then `raise_service_request`.
- *"An online payment I never made, and block my card"* → two requests in parallel.
- *"Can I get travel insurance?"* → a second search in other words, a refusal, then code raises a request.

## Observability - the agent path

Every reply carries a trace: each model call, tool call and check, with its timing, status, tokens and cost.
It also records the prompt version, the retrieval ranks, and which passages were withheld and why.

- **In the UI**, the Trace tab shows it per reply, and Operations shows latency, cost per conversation, cache
  share and errors.
- **On disk**, one JSON line per turn in `backend/var/traces/`. Six examples are in
  [docs/SAMPLE_TRACES.md](docs/SAMPLE_TRACES.md).

## Tool design and usage

The LLM picks *which* tool to call. The tools do the work and return **evidence**, which is the only thing
the agent may cite.

| Tool | Purpose | What it cannot do |
|---|---|---|
| `search_policy` | Hybrid search over active policy passages | Return a draft, injected, superseded or internal passage |
| `get_account_state` | Supplied contract. Returns the allowed fields and the results of the policy checks | Take a customer id, or reveal a score, flag or risk band |
| `raise_service_request` | Supplied contract. One request per issue, in a queue named by POL-SVC-006 | Guess a queue, or raise the same request twice in a turn |

No tool can approve, refund or block anything, so an injected instruction to do so has nothing to call.

## Key design decisions

- **Decisions in code.** Limit, fee and interest rules are plain functions: same input, same decision. Each
  names the policy wording it encodes, and the service refuses to start if that wording changes.
- **Citations enforced, not requested.** Quotes must be verbatim and figures must appear in the cited source.
  One repair, then a person takes over.
- **Only governed text is policy.** Drafts, injected notes and superseded paragraphs never reach the LLM.
- **Private by default.** The LLM sees an allow-list of account fields. Scores, flags and names are not on it.
- **Verified statements are streamed, not tokens.** An unverified claim on screen cannot be taken back.
- **Failure is designed.** Account timeout, model outage, retrieval miss, poisoned policy and conflicting
  policies each have a defined reply, and a switch in the UI to show it.

## Trade-offs and limitations

| Decision | Chosen | Rejected | Why | What it costs |
|---|---|---|---|---|
| **Credit and fee rules** | Python functions | LLM reasons over policy | Testable and repeatable | A new rule is a code change |
| **Agent loop** | About 350 lines of our own | LangGraph, hosted agents | Verification and fallback sit in the middle of it | We maintain it |
| **Citations** | Checked against a ledger | Asking in the prompt | A prompt is a request, not a guarantee | Proves the source exists, not that it implies the claim |
| **Failed check** | One repair, then a person | Retry until it passes | Limits cost and delay | Some answerable questions are handed over |
| **Retrieval** | BM25 + local embeddings | One method, or a hosted model | Finds more than either alone, with no extra supplier | The embedding model is English only |
| **LLM** | Claude Opus 5.5 at low effort, Sonnet 5.5 as fallback | A cheaper model first | Accuracy matters most here | About $0.02 and 5 seconds a turn. Not yet compared with a cheaper model |
| **CI gate** | Committed results with a fingerprint | A live run on every push | No key in CI, no cost | Someone must re-run it after a change |
| **State** | In process memory | Redis, PostgreSQL | Enough for one process | Lost on restart, one replica only |

## What I deliberately did not build

- **Automatic approval of limit increases.** The accounts have no income or debt data, so any approval would
  be invented.
- **Login.** The UI lets you pick a customer. In production the id comes from the session. The LLM already
  has no way to choose it.
- **A vector database or an agent framework.** With 12 documents they add things to operate, not capability.
- **An answer cache.** Most answers depend on the account, and a wrong hit is a data breach.

## What I would do next, given another day

1. A second, independent check that the cited words actually *imply* the claim.
2. Conflict detection between policies when documents are loaded, not when a customer asks.
3. Repeated evaluation runs, to report how much results vary. Today's figure is one run.

## What I would not trust, and how you would find out

- **A cited claim can still be wrong.** In the recorded run EV-005 passes but says "you've had your card with us
  for 3 months", when the record says 3 months of *repayment history*. Have a person compare statement and
  quote on a weekly sample of traces.
- **Statements marked conversational are checked only for figures and forbidden claims.** In an early run an
  invented fact about credit bureaus passed this way. The prompt now forbids it, but code does not. Search
  traces for uncited statements.
- **The injection filter is made of English patterns.** A reworded or Hindi attack can pass it. What holds
  regardless is that no tool can approve anything.
- **I wrote both the evaluation and the agent.** Fresh cases from someone else are the real test.

## Quickstart

You need [uv](https://docs.astral.sh/uv/) (it installs Python for you), Node 22 and an Anthropic API key. Use one
terminal for the backend and one for the frontend.

1. **Backend** - see [backend/README.md](backend/README.md):
   ```bash
   cd backend
   cp .env.example .env                     # fill ANTHROPIC_API_KEY
   uv sync
   uv run card-agent serve                  # http://localhost:8000 (OpenAPI docs at /docs)
   ```
   The first start downloads a small embedding model (about 70 MB). There is no database to set up.
2. **Frontend** - see [frontend/README.md](frontend/README.md):
   ```bash
   cd frontend
   npm install
   npm run dev                              # http://localhost:5173
   ```
3. **Tests and evaluation** (from `backend/`):
   ```bash
   uv run pytest                            # no key or network needed
   uv run card-agent eval run               # all cases against the live model, about $0.75
   ```

If port 8000 is taken, start the backend with `--port 8010` and the frontend with
`API_URL=http://localhost:8010 npm run dev`. To run everything on one port, use `npm run build` and the
backend serves the UI itself.

## Code quality

- **Backend:** 101 tests that need no network or key, and Ruff for linting and formatting.
- **Frontend:** strict TypeScript, and tests for the stream parser and quote highlighting.
- **CI** runs all of it plus the evaluation gate, which fails if the agent changed after it was last evaluated.
- **Pre-commit hooks:** `uvx pre-commit install`.

Deep dives: [architecture and scale](docs/ARCHITECTURE.md) · [how to extend it](CLAUDE.md). Built with
Claude Code.
