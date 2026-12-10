/** Drop Markdown table syntax, keeping one row per line and a wide gap between columns. */
export const plainTable = (passage: string) =>
  passage
    .replace(/^\|[\s|:-]+\|\n/gm, "")
    .replace(/^\| | \|$/gm, "")
    .replace(/ \| /g, "    ");

/**
 * Find a quote inside its passage, ignoring case, spacing and table pipes. These are the same
 * liberties the backend verifier allows. Returns [before, match, after], or null if it is absent.
 */
export function findQuote(passage: string, quote: string): [string, string, string] | null {
  const parts = quote.split(/[\s|*]+/).filter(Boolean);
  if (parts.length === 0) return null;
  const pattern = parts
    .map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/[-–—]/g, "[-–—]"))
    .join("[\\s|*]+");
  const match = new RegExp(pattern, "i").exec(passage);
  if (!match) return null;
  const end = match.index + match[0].length;
  return [passage.slice(0, match.index), match[0], passage.slice(end)];
}
