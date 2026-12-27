import { useState, type ReactNode } from "react";

/** A small set of views where exactly one is shown. */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: readonly (readonly [T, string])[];
  onChange: (value: T) => void;
}) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map(([id, name]) => (
        <button key={id} type="button" aria-pressed={id === value} onClick={() => onChange(id)}>
          {name}
        </button>
      ))}
    </div>
  );
}

export function SearchBox({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex min-w-0 flex-col">
      {label}
      <input
        type="search"
        className="field w-64 max-w-full"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

type Key<T> = (row: T) => number | string | null | undefined;
type Sort = { name: string; descending: boolean } | null;

/** Rows in their given order until a column is chosen: up, then down, then given order again. */
export function useSort<T>(rows: T[], keys: Record<string, Key<T>>) {
  const [sort, setSort] = useState<Sort>(null);
  const toggle = (name: string) =>
    setSort((now) =>
      now?.name !== name
        ? { name, descending: false }
        : now.descending
          ? null
          : { name, descending: true },
    );
  let sorted = rows;
  if (sort) {
    const key = keys[sort.name];
    sorted = [...rows].sort((a, b) => {
      const x = key(a);
      const y = key(b);
      // Missing values stay at the bottom whichever way the column runs.
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
      const order =
        typeof x === "number" && typeof y === "number"
          ? x - y
          : String(x).localeCompare(String(y), "en", { numeric: true });
      return sort.descending ? -order : order;
    });
  }
  return { sorted, sort, toggle };
}

export function SortHeader({
  name,
  sort,
  toggle,
  num,
  children,
}: {
  name: string;
  sort: Sort;
  toggle: (name: string) => void;
  num?: boolean;
  children: ReactNode;
}) {
  const active = sort?.name === name;
  return (
    <th
      scope="col"
      className={num ? "num" : undefined}
      aria-sort={active ? (sort.descending ? "descending" : "ascending") : undefined}
    >
      <button type="button" className="sort" onClick={() => toggle(name)}>
        {children}
        <span aria-hidden="true">{active ? (sort.descending ? " ▼" : " ▲") : " ↕"}</span>
      </button>
    </th>
  );
}
