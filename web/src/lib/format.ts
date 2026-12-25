import type { Interval } from "./api";

export const percent = (value: number) => `${(value * 100).toFixed(1)}%`;

export const percentRange = (i: Interval) => `[${percent(i.low)}, ${percent(i.high)}]`;

/** A difference between two rates, in percentage points with its sign. */
export const points = (value: number) => {
  const rounded = (value * 100).toFixed(1);
  return value > 0 && rounded !== "0.0" ? `+${rounded}` : rounded === "-0.0" ? "0.0" : rounded;
};

export const pointRange = (i: Interval) => `[${points(i.low)}, ${points(i.high)}]`;

export const count = (value: number) => value.toLocaleString("en-GB");

export const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

export function day(iso: string): string {
  const date = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export const words = (value: string) => value.replaceAll("_", " ");
