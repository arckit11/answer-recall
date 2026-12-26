import {
  CartesianGrid,
  ErrorBar,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { Interval } from "../lib/api";
import { Scroll } from "./Scroll";

export interface DotRow {
  label: string;
  interval: Interval;
}

interface Props {
  rows: DotRow[];
  title: string;
  axis: string;
  min: number;
  max: number;
  format: (value: number) => string;
}

/** Dots with intervals, in percent or points, always followed by the same numbers as a table. */
export function DotPlot({ rows, title, axis, min, max, format }: Props) {
  const data = rows.map((row) => ({
    label: row.label,
    value: row.interval.value * 100,
    error: [
      (row.interval.value - row.interval.low) * 100,
      (row.interval.high - row.interval.value) * 100,
    ],
    interval: row.interval,
  }));
  const step = (max - min) / 4;
  // Rounded, or a tick reads 10.000000000000004.
  const ticks = [0, 1, 2, 3, 4].map((i) => Math.round((min + i * step) * 1000) / 10);

  return (
    <figure className="panel">
      <figcaption className="small muted mb-2">{title}</figcaption>
      <div role="img" aria-label={`${title}. The table below has the same numbers.`}>
        <ResponsiveContainer width="100%" height={rows.length * 36 + 56}>
          <ScatterChart margin={{ top: 4, right: 16, bottom: 24, left: 8 }} accessibilityLayer={false}>
            <CartesianGrid stroke="var(--line)" horizontal={false} />
            <XAxis
              type="number"
              dataKey="value"
              domain={[min * 100, max * 100]}
              ticks={ticks}
              stroke="var(--muted)"
              tick={{ fill: "var(--muted)", fontSize: 13 }}
              label={{ value: axis, position: "bottom", fill: "var(--muted)", fontSize: 13 }}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={92}
              allowDuplicatedCategory={false}
              stroke="var(--muted)"
              tick={{ fill: "var(--ink)", fontSize: 13 }}
              reversed
            />
            {min < 0 && <ReferenceLine x={0} stroke="var(--muted)" strokeDasharray="6 4" />}
            <Tooltip
              cursor={false}
              content={({ active, payload }) => {
                const row = payload?.[0]?.payload as (typeof data)[number] | undefined;
                if (!active || !row) return null;
                return (
                  <p className="small border border-muted bg-surface px-2 py-1">
                    {row.label}: {format(row.interval.value)} [{format(row.interval.low)},{" "}
                    {format(row.interval.high)}]
                  </p>
                );
              }}
            />
            <Scatter data={data} fill="var(--accent)" isAnimationActive={false}>
              <ErrorBar
                dataKey="error"
                direction="x"
                stroke="var(--accent)"
                strokeWidth={2}
                width={8}
                isAnimationActive={false}
              />
            </Scatter>
          </ScatterChart>
        </ResponsiveContainer>
      </div>
      <Scroll label={`${title}: table`}>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col" className="num">
                Value
              </th>
              <th scope="col" className="num">
                95% interval
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <th scope="row">{row.label}</th>
                <td className="num">{format(row.interval.value)}</td>
                <td className="num">
                  [{format(row.interval.low)}, {format(row.interval.high)}]
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Scroll>
    </figure>
  );
}
