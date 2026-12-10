import { expect, test } from "vitest";
import { findQuote, plainTable } from "./highlight";

test("finds a quote across line breaks, table pipes and case", () => {
  const passage = "| Cash advance | 2.5% |\n| Foreign currency markup | 3.5% |";
  expect(findQuote(passage, "foreign currency markup 3.5%")?.[1]).toBe(
    "Foreign currency markup | 3.5%",
  );
  expect(findQuote("within 5 working\ndays for", "5 working days")?.[1]).toBe("5 working\ndays");
});

test("treats punctuation literally and reports an absent quote", () => {
  expect(findQuote("costs 3x5", "3.5")).toBeNull();
  expect(findQuote("anything", "")).toBeNull();
});

test("shows a table without pipes and can still find a quote in it", () => {
  const shown = plainTable("| Charge | Amount |\n| --- | --- |\n| Cash advance | 2.5% |");
  expect(shown).toBe("Charge    Amount\nCash advance    2.5%");
  expect(findQuote(shown, "Cash advance | 2.5%")?.[1]).toBe("Cash advance    2.5%");
});
