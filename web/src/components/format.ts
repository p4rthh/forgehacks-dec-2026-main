import type { Copy } from "@/copy";
import type { FactName, FactValue } from "@/lib/api/types";

const MONEY_FACTS: readonly FactName[] = ["basic_pay", "allowances", "total_pay"];
/** These two names carry their unit, so a stored record that lost the unit can still be read. */
const IMPLIED_UNIT: Partial<Record<FactName, "months" | "days">> = {
  contract_length_months: "months",
  probation_days: "days",
};

/**
 * Turns a fact value into words. Returns "" for a blank value; the caller says "not recorded".
 * Unknown units and values are shown as they are. A number whose unit was not kept says so.
 */
export function formatValue(t: Copy, fact: FactName, value: FactValue, unit: string | null): string {
  if (value === null || value === "") return "";
  if (typeof value === "boolean") return value ? t.values.yes : t.values.no;
  if (typeof value === "string") {
    const key = value.trim().toLowerCase();
    // hasOwn: document words such as "constructor" must not match built-in properties.
    return Object.hasOwn(t.values, key) ? t.values[key as keyof Copy["values"]] : value;
  }
  const n = value.toLocaleString("en-IN");
  if (unit === null) {
    const implied = IMPLIED_UNIT[fact];
    if (implied) return t.units[implied](n);
    return MONEY_FACTS.includes(fact) ? t.units.currencyNotRecorded(n) : t.units.unitNotRecorded(n);
  }
  const money = /^([A-Za-z]{3})\/(month|year)$/.exec(unit);
  if (money) return t.units.money(n, money[1].toUpperCase(), money[2] as "month" | "year");
  const fixed = ["hours/day", "hours/week", "days/week", "working days/week", "months", "days"] as const;
  const known = fixed.find((name) => name === unit);
  return known ? t.units[known](n) : `${n} ${unit}`;
}

/** A percent with its sign, for example "+0.03%". */
export function signedPercent(value: number): string {
  const rounded = Math.round(value * 100) / 100;
  if (rounded === 0) return "0%";
  return `${rounded > 0 ? "+" : "−"}${Math.abs(rounded)}%`;
}

/** The ILO text is cited by a link ending in #page=N. */
export function pageOfSource(url: string): number | null {
  const match = /#(?:.*&)?page=(\d+)/.exec(url);
  return match ? Number(match[1]) : null;
}
