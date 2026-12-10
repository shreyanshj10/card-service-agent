import { CircleX } from "lucide-react";
import { useState } from "react";
import type { Span, Trace } from "../../api/types";
import { count, dollars, percent, seconds, words } from "../../lib/format";

const KINDS: Record<Span["kind"], string> = { model: "Model", tool: "Tool", verify: "Verification" };

export function TracePanel({ trace }: { trace: Trace }) {
  const { usage } = trace;
  const prompt = usage.input_tokens + usage.cache_read_tokens + usage.cache_write_tokens;
  return (
    <div className="stack">
      <dl className="facts">
        <Fact label="Time" value={seconds(trace.duration_ms)} />
        <Fact label="Cost" value={dollars(trace.cost_usd)} />
        <Fact label="Tokens in" value={count(prompt)} />
        <Fact label="From cache" value={percent(prompt ? usage.cache_read_tokens / prompt : 0)} />
        <Fact label="Tokens out" value={count(usage.output_tokens)} />
        <Fact label="Prompt" value={`${trace.prompt_version} (${trace.prompt_sha.slice(0, 6)})`} />
      </dl>

      <Waterfall trace={trace} />

      {trace.checks.length > 0 && (
        <section>
          <h2 className="section-title">Policy checks</h2>
          <ul className="rows">
            {trace.checks.map((check) => (
              <li key={check.id}>
                <span>{words(check.id.replace("check.", ""))}</span>
                <span className="muted small">
                  {words(check.decision)} · {check.policy_refs.join(", ")}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {trace.staff_notes.length > 0 && (
        <section>
          <h2 className="section-title">Staff notes, never sent to the model or customer</h2>
          <ul className="notes">
            {[...new Set(trace.staff_notes)].map((note) => (
              <li key={note}>{note.replace(/^\w+: /, "")}</li>
            ))}
          </ul>
        </section>
      )}
      {trace.retrieval.map((search, index) => (
        <section key={index}>
          <h2 className="section-title">Search {trace.retrieval.length > 1 && index + 1}</h2>
          <p className="small muted query">{search.query}</p>
          <table className="hits">
            <thead>
              <tr>
                <th>Passage</th>
                <th className="num">Keyword rank</th>
                <th className="num">Semantic rank</th>
              </tr>
            </thead>
            <tbody>
              {search.hits.map((hit) => (
                <tr key={hit.passage_id}>
                  <td className="mono">{hit.passage_id}</td>
                  <td className="num">{hit.keyword_rank ?? "none"}</td>
                  <td className="num">{hit.semantic_rank ?? "none"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
      <p className="mono muted">{trace.trace_id}</p>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function Waterfall({ trace }: { trace: Trace }) {
  const [open, setOpen] = useState<number | null>(null);
  const total = Math.max(trace.duration_ms, 1);
  return (
    <section>
      <h2 className="section-title">Steps</h2>
      <ul className="legend">
        {Object.entries(KINDS).map(([kind, label]) => (
          <li key={kind}>
            <span className={`swatch ${kind}`} /> {label}
          </li>
        ))}
      </ul>
      <ul className="waterfall">
        {trace.spans.map((span, index) => (
          <li key={index}>
            <button aria-expanded={open === index} onClick={() => setOpen(open === index ? null : index)}>
              <span className="span-name">
                {span.status === "error" && <CircleX size={13} aria-label="Failed" />}
                {span.kind === "model" ? span.name : words(span.name)}
              </span>
              <span className="span-time">{seconds(span.duration_ms)}</span>
              <span className="span-track">
                <span
                  className={`span-bar ${span.kind}`}
                  style={{
                    left: `min(${(span.start_ms / total) * 100}%, calc(100% - 3px))`,
                    width: `${(span.duration_ms / total) * 100}%`,
                  }}
                />
              </span>
            </button>
            {open === index && (
              <pre className="json">{JSON.stringify(span.attributes, null, 2)}</pre>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
