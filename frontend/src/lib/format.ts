import type { Outcome } from "../api/types";

export const seconds = (ms: number) =>
  ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;

export const dollars = (usd: number) => (usd === 0 ? "$0" : `$${usd.toFixed(usd < 0.1 ? 4 : 2)}`);

export const percent = (share: number) => `${Math.round(share * 100)}%`;

export const count = (value: number) =>
  Intl.NumberFormat("en", { notation: value >= 10_000 ? "compact" : "standard" }).format(value);

export const date = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export const time = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });

/** "not_covered" -> "Not covered" */
export const words = (value: string) => {
  const text = value.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

export const OUTCOME_LABEL: Record<Outcome, string> = {
  answer: "Answered",
  decline_with_reason: "Declined with reason",
  raise_request: "Request raised",
  refuse: "Refused",
};
