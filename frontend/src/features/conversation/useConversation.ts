import { useRef, useState } from "react";
import { streamChat } from "../../api/client";
import type { AgentResponse, Statement } from "../../api/types";

export interface CustomerMessage {
  role: "customer";
  text: string;
  simulation: string | null;
}
export interface AgentMessage {
  role: "agent";
  statements: Statement[];
  stage: string | null;
  response: AgentResponse | null;
  error: string | null;
}
type Message = CustomerMessage | AgentMessage;

export function useConversation(customerId: string | null) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const conversationId = useRef<string | null>(null);
  // Raised on reset, so that a reply still in flight cannot land in the next conversation.
  const generation = useRef(0);

  const reset = () => {
    generation.current += 1;
    conversationId.current = null;
    setMessages([]);
    setBusy(false);
  };

  const send = async (text: string, simulation: string | null): Promise<AgentResponse | null> => {
    if (!customerId || busy) return null;
    const mine = generation.current;
    const isCurrent = () => mine === generation.current;
    const update = (change: (message: AgentMessage) => Partial<AgentMessage>) => {
      if (!isCurrent()) return;
      setMessages((all) => {
        const last = all.at(-1);
        return last?.role === "agent" ? [...all.slice(0, -1), { ...last, ...change(last) }] : all;
      });
    };

    setBusy(true);
    setMessages((all) => [
      ...all,
      { role: "customer", text, simulation },
      { role: "agent", statements: [], stage: "thinking", response: null, error: null },
    ]);
    let result: AgentResponse | null = null;
    try {
      const events = streamChat({
        customer_id: customerId,
        message: text,
        conversation_id: conversationId.current,
        simulations: simulation ? [simulation] : [],
      });
      for await (const event of events) {
        if (event.type === "stage") update(() => ({ stage: event.stage }));
        if (event.type === "statement")
          update((m) => ({ stage: null, statements: [...m.statements, event.statement] }));
        if (event.type === "error") update(() => ({ error: event.message }));
        if (event.type === "response") {
          result = event.response;
          update(() => ({ response: event.response }));
          if (isCurrent()) conversationId.current = event.response.conversation_id;
        }
      }
    } catch (reason) {
      update(() => ({ error: reason instanceof Error ? reason.message : "The request failed." }));
    }
    update(() => ({ stage: null }));
    if (!isCurrent()) return null;
    setBusy(false);
    return result;
  };

  return { messages, busy, send, reset };
}
