import { FileText, MessageSquare, Scale, ShieldX, Ticket, UserRound, type LucideIcon } from "lucide-react";
import { useEffect, useRef } from "react";
import type { AgentResponse, Citation, EvidenceKind, Trace } from "../../api/types";
import { Badge, Notice } from "../../components/ui";
import { words } from "../../lib/format";
import { findQuote, plainTable } from "./highlight";

const KIND: Record<EvidenceKind, { label: string; icon: LucideIcon }> = {
  policy: { label: "Policy", icon: FileText },
  account: { label: "Account", icon: UserRound },
  check: { label: "Policy check", icon: Scale },
  request: { label: "Service request", icon: Ticket },
  customer: { label: "Customer", icon: MessageSquare },
};

interface Props {
  response: AgentResponse;
  trace: Trace | null;
  selected: string | null;
  onSelect: (sourceId: string) => void;
}

export function SourcesPanel({ response, trace, selected, onSelect }: Props) {
  const citations = response.statements.flatMap((s) => s.citations);
  const sources = [...new Set(citations.map((c) => c.source_id))].map((id) =>
    citations.filter((c) => c.source_id === id),
  );
  const hits = trace?.retrieval.flatMap((r) => r.hits) ?? [];
  const withheld = [
    ...new Map(
      trace?.retrieval.flatMap((r) => r.withheld).map((h) => [h.passage_id, h]) ?? [],
    ).values(),
  ];

  return (
    <div className="stack">
      {sources.length === 0 && (
        <Notice title="This reply makes no factual claims">So there is nothing to cite.</Notice>
      )}
      {sources.map((group, index) => (
        <Source
          key={group[0]!.source_id}
          number={index + 1}
          citations={group}
          passage={hits.find((h) => h.passage_id === group[0]!.source_id)?.text}
          selected={selected === group[0]!.source_id}
          onSelect={() => onSelect(group[0]!.source_id)}
        />
      ))}
      {withheld.length > 0 && (
        <section>
          <h2 className="section-title">Matched, but withheld from the model</h2>
          <ul className="withheld">
            {withheld.map((hit) => (
              <li key={hit.passage_id}>
                <div className="withheld-head">
                  <span className="mono">{hit.passage_id}</span>
                  <Badge tone={hit.status === "suspected_injection" ? "bad" : "mute"} icon={ShieldX}>
                    {words(hit.status)}
                  </Badge>
                </div>
                <p className="small muted">{hit.status_reason}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

interface SourceProps {
  number: number;
  citations: Citation[];
  passage: string | undefined;
  selected: boolean;
  onSelect: () => void;
}

function Source({ number, citations, passage, selected, onSelect }: SourceProps) {
  const element = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (selected) element.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  const first = citations[0]!;
  const { label, icon: Icon } = KIND[first.kind];
  const text = plainTable(passage ?? first.quote);
  const found = first.kind === "policy" ? findQuote(text, first.quote) : null;

  return (
    <button ref={element} className="source" aria-pressed={selected} onClick={onSelect}>
      <span className="source-head">
        <span className="cite" aria-hidden>
          {number}
        </span>
        <span className="source-title">{first.title}</span>
        <span className="source-kind">
          <Icon size={13} aria-hidden /> {label}
        </span>
      </span>
      <span className="source-text">
        {found ? (
          <>
            {found[0]}
            <mark>{found[1]}</mark>
            {found[2]}
          </>
        ) : (
          text
        )}
      </span>
    </button>
  );
}
