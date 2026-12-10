import { readEvents } from "./sse";
import type {
  Customer,
  EvaluationReport,
  Health,
  Metrics,
  StreamEvent,
  Trace,
} from "./types";

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`/api${path}`);
  if (!response.ok) throw new Error(await describe(response));
  return response.json() as Promise<T>;
}

async function describe(response: Response): Promise<string> {
  const body = await response.json().catch(() => null);
  return typeof body?.detail === "string" ? body.detail : `The server returned ${response.status}.`;
}

export const api = {
  health: () => get<Health>("/health"),
  customers: () => get<Customer[]>("/customers"),
  traces: () => get<Trace[]>("/traces"),
  trace: (id: string) => get<Trace>(`/traces/${id}`),
  metrics: () => get<Metrics>("/metrics"),
  evaluations: () => get<EvaluationReport>("/evaluations"),
};

export interface ChatTurn {
  customer_id: string;
  message: string;
  conversation_id: string | null;
  simulations: string[];
}

export async function* streamChat(turn: ChatTurn): AsyncGenerator<StreamEvent> {
  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(turn),
  });
  if (!response.ok || !response.body) throw new Error(await describe(response));
  yield* readEvents<StreamEvent>(response.body);
}
