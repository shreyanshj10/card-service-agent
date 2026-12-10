import "./inspector.css";
import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../api/client";
import type { Trace } from "../../api/types";
import { Notice } from "../../components/ui";
import type { Selection } from "../conversation/ConversationView";
import { SourcesPanel } from "./SourcesPanel";
import { TracePanel } from "./TracePanel";

const TABS = { sources: "Sources", trace: "Trace", json: "Response" } as const;
type Tab = keyof typeof TABS;

interface Props {
  selection: Selection | null;
  open: boolean;
  onClose: () => void;
  onSelectSource: (sourceId: string) => void;
}

export function Inspector({ selection, open, onClose, onSelectSource }: Props) {
  const [tab, setTab] = useState<Tab>("sources");
  const [trace, setTrace] = useState<Trace | null>(null);
  const traceId = selection?.response.trace_id;

  useEffect(() => {
    setTrace(null);
    if (!traceId) return;
    let current = true;
    api.trace(traceId).then(
      (loaded) => current && setTrace(loaded),
      () => {}, // The sources tab still works from the response alone.
    );
    return () => {
      current = false;
    };
  }, [traceId]);
  useEffect(() => {
    if (selection?.sourceId) setTab("sources");
  }, [selection]);

  return (
    <aside className={`inspector ${open ? "open" : ""}`} aria-label="How this was answered">
      <div className="tabs" role="tablist">
        {Object.entries(TABS).map(([key, label]) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key as Tab)}
          >
            {label}
          </button>
        ))}
        <button className="icon-button inspector-close" onClick={onClose} aria-label="Close">
          <X size={17} />
        </button>
      </div>
      <div className="inspector-body" role="tabpanel">
        {!selection ? (
          <Notice title="Nothing to inspect yet">
            Ask a question to see the sources, steps and cost behind the reply.
          </Notice>
        ) : tab === "sources" ? (
          <SourcesPanel
            response={selection.response}
            trace={trace}
            selected={selection.sourceId}
            onSelect={onSelectSource}
          />
        ) : tab === "trace" ? (
          trace ? (
            <TracePanel trace={trace} />
          ) : (
            <Notice title="Loading the trace" />
          )
        ) : (
          <pre className="json">{JSON.stringify(selection.response, null, 2)}</pre>
        )}
      </div>
    </aside>
  );
}
