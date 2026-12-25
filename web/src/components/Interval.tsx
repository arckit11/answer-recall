import type { Interval } from "../lib/api";

/**
 * A point and its interval on a fixed scale, drawn beside the same numbers in text.
 * The scale is given by the caller so rows can be compared and are never cropped.
 */
export function IntervalBar({ value, min, max }: { value: Interval; min: number; max: number }) {
  const at = (x: number) => `${((Math.min(Math.max(x, min), max) - min) / (max - min)) * 100}%`;
  return (
    <span className="relative block h-4 w-40" aria-hidden="true">
      <span className="absolute top-[7px] h-px w-full bg-line" />
      {min < 0 && <span className="absolute top-0 h-4 w-px bg-muted" style={{ left: at(0) }} />}
      <span
        className="absolute top-[6px] h-[3px] bg-accent"
        style={{ left: at(value.low), width: `calc(${at(value.high)} - ${at(value.low)})` }}
      />
      <span
        className="absolute top-1 -ml-1 size-2 rounded-full bg-accent"
        style={{ left: at(value.value) }}
      />
    </span>
  );
}

export function Scale({ min, max, unit }: { min: number; max: number; unit: string }) {
  return (
    <span className="flex w-40 justify-between font-mono text-[13px] font-normal">
      <span>
        {Math.round(min * 100)}
        {unit}
      </span>
      <span>
        {Math.round(max * 100)}
        {unit}
      </span>
    </span>
  );
}
