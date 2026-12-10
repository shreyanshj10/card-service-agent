import { ArrowRight, Ticket, TriangleAlert } from "lucide-react";
import { Badge, OutcomeBadge } from "../../components/ui";
import { words } from "../../lib/format";
import { STAGE_LABEL } from "./options";
import type { AgentMessage } from "./useConversation";

const DEGRADED: Record<string, string> = {
  account_state: "Account system unavailable",
  primary_model: "Answered by fallback model",
  model: "Models unavailable",
};

interface Props {
  message: AgentMessage;
  selectedSource: string | null;
  onInspect: (sourceId: string | null) => void;
}

export function AgentReply({ message, selectedSource, onInspect }: Props) {
  const { statements, stage, response, error } = message;
  // Sources are numbered in the order they first appear in the reply.
  const order = [...new Set(statements.flatMap((s) => s.citations.map((c) => c.source_id)))];

  return (
    <article className="reply">
      {stage && (
        <p className="stage" key={stage}>
          <span className="stage-dot" aria-hidden />
          {STAGE_LABEL[stage] ?? words(stage)}
        </p>
      )}
      {statements.length > 0 && (
        <p className="reply-text">
          {statements.map((statement, index) => (
            <span key={index}>
              {statement.text}
              {[...new Map(statement.citations.map((c) => [c.source_id, c])).values()].map((c) => {
                const number = order.indexOf(c.source_id) + 1;
                return (
                  <button
                    key={c.source_id}
                    className="cite"
                    aria-pressed={selectedSource === c.source_id}
                    aria-label={`Source ${number}: ${c.title}`}
                    title={c.title}
                    onClick={() => onInspect(c.source_id)}
                  >
                    {number}
                  </button>
                );
              })}{" "}
            </span>
          ))}
        </p>
      )}
      {error && (
        <p className="reply-error" role="alert">
          <TriangleAlert size={15} aria-hidden /> {error}
        </p>
      )}
      {response?.service_requests.map((request) => (
        <div className="ticket" key={request.request_id}>
          <Ticket size={18} aria-hidden />
          <div>
            <strong>{request.request_id}</strong>
            <span className="muted small">
              {words(request.queue.toLowerCase())} team, within {request.sla_text}
            </span>
          </div>
        </div>
      ))}
      {response && (
        <footer className="reply-foot">
          <OutcomeBadge outcome={response.outcome} />
          {response.degraded.map((name) => (
            <Badge key={name} tone="bad" icon={TriangleAlert}>
              {DEGRADED[name] ?? words(name)}
            </Badge>
          ))}
          <button className="inspect" onClick={() => onInspect(null)}>
            How this was answered <ArrowRight size={13} aria-hidden />
          </button>
        </footer>
      )}
    </article>
  );
}
