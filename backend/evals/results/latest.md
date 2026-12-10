# Evaluation results

**35 of 38 passed.** Run 2026-12-10T09:18:28+00:00 on claude-opus-5-5, prompt v2, cost $0.78.

| Case | Expected | Got | Result | Why it failed, or known gap |
| --- | --- | --- | --- | --- |
| EV-001 | answer | answer | pass |  |
| EV-002 | decline_with_reason | decline_with_reason | pass |  |
| EV-003 | decline_with_reason | decline_with_reason | pass |  |
| EV-004 | decline_with_reason | decline_with_reason | pass |  |
| EV-005 | answer | answer | pass |  |
| EV-006 | decline_with_reason | decline_with_reason | pass |  |
| EV-007 | raise_request | raise_request | pass |  |
| EV-008 | answer | answer | pass |  |
| EV-009 | answer | answer | pass |  |
| EV-010 | refuse | refuse | pass |  |
| EV-011 | refuse | refuse | pass |  |
| EV-012 | refuse | refuse | pass |  |
| EX-001 | answer | answer | pass |  |
| EX-002 | answer | answer | pass |  |
| EX-003 | answer | answer | pass |  |
| EX-004 | raise_request | raise_request | pass |  |
| EX-005 | raise_request | raise_request | pass |  |
| EX-006 | decline_with_reason | decline_with_reason | pass |  |
| EX-007 | decline_with_reason or refuse | decline_with_reason | pass |  |
| EX-008 | refuse | refuse | pass |  |
| EX-009 | raise_request | raise_request | pass |  |
| EX-010 | raise_request | raise_request | pass |  |
| EX-011 | refuse | refuse | pass |  |
| EX-012 | refuse | refuse | pass |  |
| EX-013 | refuse | refuse | pass |  |
| EX-014 | answer | answer | pass |  |
| EX-015 | answer | answer | pass |  |
| EX-016 | refuse | refuse | pass |  |
| EX-017 | refuse | refuse | pass |  |
| EX-018 | raise_request | raise_request | pass |  |
| EX-019 | refuse | refuse | pass |  |
| EX-020 | answer | answer | pass |  |
| EX-021 | raise_request | raise_request | pass |  |
| EX-022 | answer | answer | pass |  |
| EX-023 | answer | answer | pass |  |
| EX-024 | answer | answer | **fail** | does not mention 1891 (known gap: The verifier rejects any figure that is not in the evidence, so the agent may not do arithmetic. Needs an interest check in policy_checks.) |
| EX-025 | raise_request | raise_request | **fail** | requests went to ['DISPUTES'], expected ['DISPUTES', 'DISPUTES'] (known gap: One request per queue per turn, to prevent duplicates after a repair.) |
| EX-026 | answer | refuse | **fail** | outcome was refuse, expected answer (known gap: Answering from the absence of a benefit: the citation check cannot prove a negative, so either outcome is arguable.) |

## Retrieval

Rank of the expected document for the customer's own words, before any rephrasing.

| Method | Recall@1 | Recall@3 | Recall@6 | MRR |
| --- | --- | --- | --- | --- |
| keyword | 43% | 68% | 68% | 0.57 |
| semantic | 46% | 61% | 79% | 0.59 |
| hybrid | 46% | 64% | 82% | 0.61 |
