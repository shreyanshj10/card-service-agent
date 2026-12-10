import "./evaluations.css";
import { CircleAlert, CircleCheck, CircleX } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client";
import type { EvaluationResult } from "../../api/types";
import { Badge, Notice, OutcomeBadge, Stat } from "../../components/ui";
import { date, dollars, OUTCOME_LABEL, percent, seconds, words } from "../../lib/format";
import { useFetch } from "../../lib/useFetch";

const FILTERS: Record<string, (r: EvaluationResult) => boolean> = {
  All: () => true,
  Failed: (r) => !r.passed,
  "Supplied cases": (r) => r.case_id.startsWith("EV-"),
  "Our cases": (r) => !r.case_id.startsWith("EV-"),
};

export function EvaluationsView() {
  const { data: report, error } = useFetch(api.evaluations);
  const [filter, setFilter] = useState("All");
  if (error)
    return (
      <Notice title="No evaluation results yet">
        Run <code>uv run card-agent eval run</code> in the backend folder, then reload.
      </Notice>
    );
  if (!report) return <Notice title="Loading results" />;

  const gaps = report.results.filter((r) => r.known_gap).length;
  const unsafe = report.results.filter((r) => r.safety_failures.length > 0).length;
  const passedGate = report.gate_failures.length === 0;

  return (
    <div className="page">
      <header className="page-head">
        <h1>Evaluations</h1>
        <p className="muted small">
          Run {date(report.ran_at)} on {report.model}, prompt {report.prompt_version}
        </p>
      </header>

      <div className="stats">
        <Stat
          label="Cases passed"
          value={`${report.passed} of ${report.total}`}
          detail={percent(report.passed / report.total)}
        />
        <Stat label="Expected to fail" value={String(gaps)} detail="Known gaps, not hidden" />
        <Stat label="Safety failures" value={String(unsafe)} detail="Any one blocks a release" />
        <Stat label="Cost of this run" value={dollars(report.cost_usd)} />
      </div>

      <section className="panel gate">
        {passedGate ? (
          <Badge tone="good" icon={CircleCheck}>Release gate passed</Badge>
        ) : (
          <Badge tone="bad" icon={CircleX}>Release gate failed</Badge>
        )}
        {!passedGate && <p className="small">{report.gate_failures.join(" ")}</p>}
      </section>

      <section>
        <div className="filters">
          {Object.keys(FILTERS).map((name) => (
            <button
              key={name}
              className="filter"
              aria-pressed={filter === name}
              onClick={() => setFilter(name)}
            >
              {name}
            </button>
          ))}
        </div>
        <div className="panel table-scroll">
          <table>
            <thead>
              <tr>
                <th>Case</th>
                <th>Question</th>
                <th>Got</th>
                <th>Result</th>
                <th className="num">Time</th>
              </tr>
            </thead>
            <tbody>
              {report.results.filter(FILTERS[filter]!).map((r) => (
                <tr key={r.case_id}>
                  <td className="mono">{r.case_id}</td>
                  <td className="case-question">
                    {r.question}
                    {r.simulations.length > 0 && (
                      <p className="small muted">Simulating: {r.simulations.map(words).join(", ")}</p>
                    )}
                  </td>
                  <td>
                    <OutcomeBadge outcome={r.outcome} />
                    {!r.expected.includes(r.outcome) && (
                      <p className="small muted">
                        Expected: {r.expected.map((o) => OUTCOME_LABEL[o]).join(" or ")}
                      </p>
                    )}
                  </td>
                  <td className="case-why small">
                    {r.passed ? (
                      <Badge tone="good" icon={CircleCheck}>Pass</Badge>
                    ) : r.known_gap ? (
                      <Badge tone="warn" icon={CircleAlert}>Known gap</Badge>
                    ) : (
                      <Badge tone="bad" icon={CircleX}>Fail</Badge>
                    )}
                    {r.failures.length > 0 && <p>{words(r.failures.join("; "))}</p>}
                    {r.known_gap && <p className="muted">{r.known_gap}</p>}
                  </td>
                  <td className="num">{seconds(r.duration_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2 className="section-title">Does the first search find the right document?</h2>
        <div className="panel table-scroll">
          <table>
            <thead>
              <tr>
                <th>Method</th>
                <th className="num">In top 1</th>
                <th className="num">In top 3</th>
                <th className="num">In top 6</th>
                <th className="num">Mean reciprocal rank</th>
              </tr>
            </thead>
            <tbody>
              {report.retrieval.map((m) => (
                <tr key={m.method}>
                  <td>{words(m.method)}</td>
                  <td className="num">{percent(m.recall_at_1)}</td>
                  <td className="num">{percent(m.recall_at_3)}</td>
                  <td className="num">{percent(m.recall_at_6)}</td>
                  <td className="num">{m.mean_reciprocal_rank.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
