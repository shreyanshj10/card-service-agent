# Card service agent

Answers card questions from bank policy and account data. Every factual claim is checked against
evidence before the customer sees it. Read `docs/ARCHITECTURE.md` before a large change.

## Commands

Run from `backend/`:

- `uv run pytest -q` (no network or key needed) and `uv run ruff check && uv run ruff format`
- `uv run card-agent serve` then open http://127.0.0.1:8000
- `uv run card-agent ask CUST-2003 "Raise my limit" --trace`
- `uv run card-agent eval run --case EX-004` for one case, `eval run` for all (costs money)
- `uv run card-agent eval gate` is what CI runs

Run from `frontend/`: `npm run dev` (proxies to port 8000), `npm test`, `npm run build`.

## Where a change goes

| To add | Do this |
| --- | --- |
| **A decision or calculation** (cash advance fee, dispute window) | New function in `policy_checks/`, returning a `CheckResult`. Register it in `policy_checks/__init__.py`. Nothing else: its result becomes citable evidence automatically. |
| **A tool** (block card, send statement) | Subclass `Tool` in `tools/`, return `Evidence`. Register it in `tools/__init__.py`. If it calls a bank system, add the call to `integrations/bank.py`. Tell the model when to use it in a new prompt version. |
| **A policy document** | Drop the `.md` in `backend/data/policy_corpus/` with the `Document ID` line. |
| **An account field the customer may hear about** | Add it to `VISIBLE_FIELDS` in `tools/account_state.py`. |
| **A prompt change** | Copy the newest file in `prompts/system/` to the next version, edit that, set `prompt_version` in `settings.py`. |
| **A failure to demonstrate** | Add to `Simulation`, inject it where it would really happen, add it to `frontend/src/features/conversation/options.ts`. |
| **A field in the response** | `AgentResponse` in `domain/models.py`, then mirror it in `frontend/src/api/types.ts`. |

For every one of these: write the test first, then add a case to `backend/evals/cases.csv`.

## Rules that must not be broken

- **Code decides, the model explains.** No credit or fee decision in the prompt.
- **Nothing reaches the customer unverified.** Do not weaken `agent/verifier.py` to make a case pass.
- **`behavioural_score`, `vulnerable_flag`, `kyc_risk_band` and the customer's name never go into a
  prompt or a response.** `VISIBLE_FIELDS` is an allow-list for this reason.
- **The customer id comes from the session.** Never make it a tool argument.
- **A check must list its `anchors`**, the exact policy wording it encodes, so that a policy change
  stops startup instead of leaving an old rule running.
- The two contracts in `backend/data/tools.md` are fixed. Do not edit anything in `backend/data/` that was supplied.
- Any change to the agent makes the committed evaluation results stale, and CI will say so. Re-run
  `eval run` and commit `backend/evals/results/`.
