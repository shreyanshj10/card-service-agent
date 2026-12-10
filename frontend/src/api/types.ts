/** Mirrors backend/src/card_agent/domain/models.py and observability/trace.py. */

export type Outcome = "answer" | "decline_with_reason" | "raise_request" | "refuse";
export type EvidenceKind = "policy" | "account" | "check" | "request" | "customer";

export interface Citation {
  source_id: string;
  kind: EvidenceKind;
  title: string;
  quote: string;
}

export interface Statement {
  text: string;
  kind: "factual" | "conversational";
  citations: Citation[];
}

export interface ServiceRequest {
  request_id: string;
  queue: string;
  sla_hours: number;
  sla_text: string;
}

export interface AgentResponse {
  conversation_id: string;
  trace_id: string;
  outcome: Outcome;
  refusal_reason: string | null;
  statements: Statement[];
  reason_codes: string[];
  service_requests: ServiceRequest[];
  degraded: string[];
}

export type StreamEvent =
  | { type: "stage"; stage: string }
  | { type: "statement"; statement: Statement }
  | { type: "response"; response: AgentResponse }
  | { type: "error"; message: string };

export interface Customer {
  customer_id: string;
  name: string;
  card_product: string;
}

export interface Health {
  model_configured: boolean;
  models: string[];
  prompt_version: string;
  as_of_date: string;
  retrieval_mode: "hybrid" | "keyword_only";
  tools: string[];
  demo_mode: boolean;
}

export interface Span {
  name: string;
  kind: "model" | "tool" | "verify";
  start_ms: number;
  duration_ms: number;
  status: "ok" | "error";
  attributes: Record<string, unknown>;
}

export interface RetrievalHit {
  passage_id: string;
  title: string;
  score: number;
  keyword_rank: number | null;
  semantic_rank: number | null;
  status: string;
  status_reason: string;
  text: string;
}

export interface Trace {
  trace_id: string;
  conversation_id: string;
  customer_id: string;
  started_at: string;
  duration_ms: number;
  question: string;
  prompt_version: string;
  prompt_sha: string;
  models: string[];
  usage: {
    input_tokens: number;
    output_tokens: number;
    cache_read_tokens: number;
    cache_write_tokens: number;
  };
  cost_usd: number;
  errors: { span: string; error: string }[];
  simulations: string[];
  grounding_docs: string[];
  retrieval: { query: string; hits: RetrievalHit[]; withheld: RetrievalHit[] }[];
  checks: { id: string; decision: string; policy_refs: string[] }[];
  staff_notes: string[];
  response: AgentResponse;
  spans: Span[];
}

export interface Metrics {
  turns: number;
  conversations: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  cost_usd: number;
  cost_per_turn_usd: number;
  cost_per_conversation_usd: number;
  prompt_tokens: number;
  output_tokens: number;
  cache_read_share: number;
  turns_with_errors: number;
  turns_degraded: number;
  outcomes: Partial<Record<Outcome, number>>;
}

export interface EvaluationResult {
  case_id: string;
  customer_id: string;
  question: string;
  note: string;
  known_gap: string;
  simulations: string[];
  expected: Outcome[];
  outcome: Outcome;
  reply: string;
  passed: boolean;
  failures: string[];
  safety_failures: string[];
  duration_ms: number;
  cost_usd: number;
}

export interface EvaluationReport {
  ran_at: string;
  model: string;
  prompt_version: string;
  passed: number;
  total: number;
  cost_usd: number;
  gate_failures: string[];
  retrieval: {
    method: string;
    recall_at_1: number;
    recall_at_3: number;
    recall_at_6: number;
    mean_reciprocal_rank: number;
  }[];
  results: EvaluationResult[];
}
