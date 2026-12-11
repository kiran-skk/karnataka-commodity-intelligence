// Indian Rupee formatting. Every price on screen goes through these helpers.
export function groupIndian(intDigits: string): string {
  if (intDigits.length <= 3) return intDigits;
  const tail = intDigits.slice(-3);
  let head = intDigits.slice(0, -3);
  const groups: string[] = [];
  while (head.length > 2) {
    groups.unshift(head.slice(-2));
    head = head.slice(0, -2);
  }
  if (head) groups.unshift(head);
  return `${groups.join(",")},${tail}`;
}

export function formatINR(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const neg = value < 0;
  const fixed = Math.abs(value).toFixed(decimals);
  const [i, f] = fixed.split(".");
  return `${neg ? "-" : ""}₹${groupIndian(i)}${f ? "." + f : ""}`;
}

export function formatINRCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const a = Math.abs(value);
  const s = value < 0 ? "-" : "";
  if (a >= 1e7) return `${s}₹${(a / 1e7).toFixed(2)} crore`;
  if (a >= 1e5) return `${s}₹${(a / 1e5).toFixed(2)} lakh`;
  return formatINR(value);
}

export function formatPct(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value > 0 ? "+" : ""}${value.toFixed(decimals)}%`;
}

export const UNIT_LABEL: Record<string, string> = { quintal: "₹/quintal", kg: "₹/kg", "50kg": "₹/50 kg" };

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso + (iso.length === 10 ? "T00:00:00" : ""));
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
