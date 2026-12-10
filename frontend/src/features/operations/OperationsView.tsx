import { CircleX, RefreshCw } from "lucide-react";
import { Fragment, useState } from "react";
import { api } from "../../api/client";
import { Badge, Notice, OutcomeBadge, Stat } from "../../components/ui";
import { count, date, dollars, percent, seconds, time } from "../../lib/format";
import { useFetch } from "../../lib/useFetch";
import { TracePanel } from "../inspector/TracePanel";

export function OperationsView() {
  const metrics = useFetch(api.metrics);
  const traces = useFetch(api.traces);
  const { data: health } = useFetch(api.health);
  const [open, setOpen] = useState<string | null>(null);
  const m = metrics.data;
  if (metrics.error) return <Notice title="Metrics are not available">{metrics.error}</Notice>;
  if (!m || !traces.data) return <Notice title="Loading metrics" />;

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Operations</h1>
          <p className="muted small">{m.turns} {m.turns === 1 ? "turn" : "turns"} since this server started.</p>
          {health && (
            <p className="muted small">
              Model {health.models[0]}, fallback {health.models.slice(1).join(", ") || "none"}, prompt{" "}
              {health.prompt_version}, accounts as of {date(health.as_of_date)}
            </p>
          )}
        </div>
        <button
          className="button"
          onClick={() => {
            metrics.reload();
            traces.reload();
          }}
        >
          <RefreshCw size={14} aria-hidden /> Refresh
        </button>
      </header>

      <div className="stats">
        <Stat
          label="Typical time to answer"
          value={seconds(m.latency_p50_ms)}
          detail={`Slowest 5%: ${seconds(m.latency_p95_ms)}`}
        />
        <Stat
          label="Cost per conversation"
          value={dollars(m.cost_per_conversation_usd)}
          detail={`${dollars(m.cost_per_turn_usd)} per turn`}
        />
        <Stat
          label="Tokens in"
          value={count(m.prompt_tokens)}
          detail={`${percent(m.cache_read_share)} read from cache`}
        />
        <Stat label="Tokens out" value={count(m.output_tokens)} />
        <Stat
          label="Turns with an error"
          value={String(m.turns_with_errors)}
          detail={`${m.turns_degraded} degraded for the customer`}
        />
      </div>

      <section>
        <h2 className="section-title">Recent turns</h2>
        <div className="panel table-scroll">
          {traces.data.length === 0 ? (
            <Notice title="No turns yet">Ask a question in the conversation tab.</Notice>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Customer</th>
                  <th>Question</th>
                  <th>Outcome</th>
                  <th className="num">Took</th>
                  <th className="num">Cost</th>
                </tr>
              </thead>
              <tbody>
                {traces.data.map((t) => (
                  <Fragment key={t.trace_id}>
                    <tr>
                      <td>{time(t.started_at)}</td>
                      <td className="mono">{t.customer_id}</td>
                      <td>
                        <button
                          className="turn-question"
                          aria-expanded={open === t.trace_id}
                          onClick={() => setOpen(open === t.trace_id ? null : t.trace_id)}
                        >
                          {t.question}
                        </button>
                      </td>
                      <td>
                        <OutcomeBadge outcome={t.response.outcome} />{" "}
                        {t.errors.length > 0 && (
                          <Badge tone="bad" icon={CircleX}>
                            {t.errors.length} {t.errors.length === 1 ? "error" : "errors"}
                          </Badge>
                        )}
                      </td>
                      <td className="num">{seconds(t.duration_ms)}</td>
                      <td className="num">{dollars(t.cost_usd)}</td>
                    </tr>
                    {open === t.trace_id && (
                      <tr>
                        <td colSpan={6}>
                          <TracePanel trace={t} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
    </div>
  );
}
