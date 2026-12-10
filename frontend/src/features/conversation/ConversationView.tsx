import "./conversation.css";
import { RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import type { AgentResponse } from "../../api/types";
import { useFetch } from "../../lib/useFetch";
import { Inspector } from "../inspector/Inspector";
import { AgentReply } from "./AgentReply";
import { Composer } from "./Composer";
import { SIMULATIONS, suggestionsFor } from "./options";
import { SetupPanel } from "./SetupPanel";
import { useConversation } from "./useConversation";

/** The reply being inspected and, optionally, the source highlighted in it. */
export interface Selection {
  response: AgentResponse;
  sourceId: string | null;
}

export function ConversationView() {
  const { data: customers } = useFetch(api.customers);
  const [chosenId, setChosenId] = useState<string | null>(null);
  const [simulation, setSimulation] = useState<string | null>(null);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [inspectorOpen, setInspectorOpen] = useState(false); // matters on narrow screens only
  const customerId = chosenId ?? customers?.[0]?.customer_id ?? null;
  const customer = customers?.find((c) => c.customer_id === customerId);
  const { messages, busy, send, reset } = useConversation(customerId);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (messages.length > 0) end.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  const startOver = () => {
    reset();
    setSelection(null);
  };
  const ask = async (text: string) => {
    const response = await send(text, simulation);
    if (response) setSelection({ response, sourceId: null });
  };

  return (
    <div className="conversation">
      <SetupPanel
        customers={customers ?? []}
        customerId={customerId}
        onCustomer={(id) => {
          setChosenId(id);
          startOver();
        }}
        simulation={simulation}
        onSimulation={setSimulation}
      />

      <section className="chat" aria-label="Conversation">
        <div className="chat-scroll">
          <div className="chat-column" role="log" aria-busy={busy}>
            {messages.length === 0 && customer && (
              <div className="welcome">
                <h1>How can we help, {customer.name.split(" ")[0]}?</h1>
                <p className="muted">
                  Answers come only from bank policy and your account. Select a source number to see
                  the words behind it.
                </p>
                <ul className="suggestions">
                  {suggestionsFor(customer.customer_id).map((question) => (
                    <li key={question}>
                      <button className="suggestion" onClick={() => ask(question)}>
                        {question}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {messages.map((message, index) => {
              if (message.role === "customer") {
                const simulated = SIMULATIONS.find((s) => s.id === message.simulation);
                return (
                  <div className="customer-message" key={index}>
                    <p>{message.text}</p>
                    {simulated && <span className="simulated">Simulating: {simulated.label}</span>}
                  </div>
                );
              }
              const { response } = message;
              const inspected = response && selection?.response.trace_id === response.trace_id;
              return (
                <AgentReply
                  key={index}
                  message={message}
                  selectedSource={inspected ? selection.sourceId : null}
                  onInspect={(sourceId) => {
                    if (!response) return;
                    setSelection({ response, sourceId });
                    setInspectorOpen(true);
                  }}
                />
              );
            })}
            <div ref={end} />
          </div>
        </div>
        <div className="chat-foot">
          <Composer disabled={busy || !customerId} onSend={ask} />
          {messages.length > 0 && (
            <button className="start-over" onClick={startOver}>
              <RotateCcw size={13} aria-hidden /> Start over
            </button>
          )}
        </div>
      </section>

      <Inspector
        selection={selection}
        open={inspectorOpen}
        onClose={() => setInspectorOpen(false)}
        onSelectSource={(sourceId) => selection && setSelection({ ...selection, sourceId })}
      />
    </div>
  );
}
