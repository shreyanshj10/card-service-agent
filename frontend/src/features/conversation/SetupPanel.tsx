import type { Customer } from "../../api/types";
import { SIMULATIONS } from "./options";

interface Props {
  customers: Customer[];
  customerId: string | null;
  onCustomer: (id: string) => void;
  simulation: string | null;
  onSimulation: (id: string | null) => void;
}

/** Demo controls: who is signed in, and what to break. */
export function SetupPanel({ customers, customerId, onCustomer, simulation, onSimulation }: Props) {
  return (
    <aside className="setup" aria-label="Demo controls">
      <section>
        <h2 className="setup-title">Signed-in customer</h2>
        <ul className="customers">
          {customers.map((c) => (
            <li key={c.customer_id}>
              <button
                className="customer"
                aria-pressed={c.customer_id === customerId}
                onClick={() => onCustomer(c.customer_id)}
              >
                <span>{c.name}</span>
                <span className="customer-meta">
                  {c.customer_id.replace("CUST-", "")} {c.card_product}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h2 className="setup-title">Break something</h2>
        <ul className="simulations">
          {SIMULATIONS.map((s) => (
            <li key={s.id}>
              <button
                className="simulation"
                role="switch"
                aria-checked={simulation === s.id}
                onClick={() => onSimulation(simulation === s.id ? null : s.id)}
              >
                <span className="switch" aria-hidden />
                <span>
                  {s.label}
                  <span className="simulation-hint">{s.hint}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </aside>
  );
}
