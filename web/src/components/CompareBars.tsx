import { useState } from "react";

import { Segmented } from "./Controls";

export interface Measure {
  value: number;
  low?: number;
  high?: number;
}

export interface Metric {
  id: string;
  label: string;
  better: "higher" | "lower";
  /** The end of the scale. Without one, the largest value shown. */
  max?: number;
  format: (value: number) => string;
}

export interface BarItem {
  id: string;
  label: string;
  emphasis?: boolean;
  values: Record<string, Measure | null>;
}

/** One measure at a time across the same items, so the bars move and can be compared. */
export function CompareBars({
  label,
  metrics,
  items,
}: {
  label: string;
  metrics: Metric[];
  items: BarItem[];
}) {
  const [chosen, setChosen] = useState(metrics[0].id);
  const metric = metrics.find((m) => m.id === chosen) ?? metrics[0];
  const top =
    metric.max ?? Math.max(...items.map((i) => i.values[metric.id]?.value ?? 0), Number.EPSILON);
  const at = (x: number) => `${(Math.min(Math.max(x / top, 0), 1) * 100).toFixed(2)}%`;
  return (
    <figure className="panel mb-3">
      <figcaption className="mb-3 flex flex-wrap items-center gap-3">
        <Segmented
          label={label}
          value={metric.id}
          onChange={setChosen}
          options={metrics.map((m) => [m.id, m.label] as const)}
        />
        <span className="small muted">
          {metric.better === "higher" ? "Longer is better." : "Shorter is better."}
          {items.some((i) => i.values[metric.id]?.low != null) && " The line is the 95% interval."}
        </span>
      </figcaption>
      <ul className="bars">
        {items.map((item) => {
          const measure = item.values[metric.id];
          return (
            <li key={item.id} className={item.emphasis ? "bar emphasis" : "bar"}>
              <span className="bar-label">{item.label}</span>
              <span className="bar-track" aria-hidden="true">
                <span className="bar-fill" style={{ width: at(measure?.value ?? 0) }} />
                {measure?.low != null && measure.high != null && (
                  <span
                    className="bar-interval"
                    style={{
                      left: at(measure.low),
                      width: `calc(${at(measure.high)} - ${at(measure.low)})`,
                    }}
                  />
                )}
              </span>
              <span className="bar-value">
                {measure ? metric.format(measure.value) : "not measured"}
              </span>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}
