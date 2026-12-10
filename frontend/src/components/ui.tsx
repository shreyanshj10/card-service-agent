import "./components.css";
import { CircleCheck, CircleSlash, ShieldQuestion, Ticket, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import type { Outcome } from "../api/types";
import { OUTCOME_LABEL } from "../lib/format";

type Tone = "good" | "warn" | "info" | "mute" | "bad";

interface BadgeProps {
  tone: Tone;
  icon: LucideIcon;
  children: ReactNode;
}

export function Badge({ tone, icon: Icon, children }: BadgeProps) {
  return (
    <span className={`badge ${tone}`}>
      <Icon size={13} strokeWidth={2.4} aria-hidden />
      {children}
    </span>
  );
}

const OUTCOME: Record<Outcome, { tone: Tone; icon: LucideIcon }> = {
  answer: { tone: "good", icon: CircleCheck },
  decline_with_reason: { tone: "warn", icon: CircleSlash },
  raise_request: { tone: "info", icon: Ticket },
  refuse: { tone: "mute", icon: ShieldQuestion },
};

export function OutcomeBadge({ outcome }: { outcome: Outcome }) {
  return <Badge {...OUTCOME[outcome]}>{OUTCOME_LABEL[outcome]}</Badge>;
}

export function Notice({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="notice">
      <strong>{title}</strong>
      {children}
    </div>
  );
}

export function Stat({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="panel stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {detail && <div className="stat-detail">{detail}</div>}
    </div>
  );
}
