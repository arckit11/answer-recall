import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { Empty, Load } from "../components/States";
import { GateMark, Mark } from "../components/Verdict";
import { DEMO, get, type RunRow, type Runs as Data } from "../lib/api";
import { count, day, percent, percentRange } from "../lib/format";
import { Scroll } from "../components/Scroll";

export function Runs() {
  const [fake, setFake] = useState(false);
  const path = fake ? "/api/runs?include_fake=true" : "/api/runs";
  const query = useQuery({ queryKey: ["runs", fake], queryFn: () => get<Data>(path) });
  return (
    <>
      <h1>Runs</h1>
      <p className="muted">
        Each run is one version of the agent answering a set of cases. The gate compares it with the
        baseline.
      </p>
      {!DEMO && (
        <label className="mb-3 flex items-center gap-2">
          <input type="checkbox" checked={fake} onChange={(e) => setFake(e.target.checked)} />
          Include scripted runs that used no real model
        </label>
      )}
      <Load query={query} what="the runs">
        {(data) =>
          data.runs.length === 0 ? (
            <Empty>No run has been saved yet.</Empty>
          ) : (
            <>
              <CompareForm data={data} />
              <Table rows={data.runs} />
            </>
          )
        }
      </Load>
    </>
  );
}

function CompareForm({ data }: { data: Data }) {
  const navigate = useNavigate();
  const [a, setA] = useState(data.baseline ?? data.runs[0]?.id ?? "");
  const [b, setB] = useState(data.runs.find((r) => r.id !== a)?.id ?? "");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    navigate(`/runs/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
  };
  // The demo only holds comparisons against the baseline.
  if (data.runs.length < 2 || (DEMO && !data.baseline)) return null;
  const select = (label: string, value: string, set: (v: string) => void, locked = false) => (
    <label className="flex min-w-0 max-w-full flex-col">
      {label}
      <select className="field" value={value} disabled={locked} onChange={(e) => set(e.target.value)}>
        {data.runs.map((r) => (
          <option key={r.id} value={r.id}>
            {r.changed.startsWith(`${r.id}:`) ? r.changed : `${r.id}: ${r.changed}`}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <form onSubmit={submit} className="mb-4 flex flex-wrap items-end gap-3">
      {select("Compare", a, setA, DEMO)}
      {select("with", b, setB)}
      <button type="submit" className="button" disabled={a === b}>
        Compare runs
      </button>
    </form>
  );
}

function Table({ rows }: { rows: RunRow[] }) {
  return (
    <Scroll label="Runs table">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Run</th>
            <th scope="col">What changed</th>
            <th scope="col">Date</th>
            <th scope="col">Commit</th>
            <th scope="col" className="num">
              Cases passing [95%]
            </th>
            <th scope="col" className="num">
              Tokens per answer
            </th>
            <th scope="col">Gate</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <th scope="row">
                <Link to={`/runs/${r.id}`} className="mono">
                  {r.id}
                </Link>
              </th>
              <td>
                {r.changed}
                {r.fake && <span className="small text-caution"> (scripted model)</span>}
                <span className="small muted block">
                  {r.suite}, {r.cases} cases × {r.repeats}
                </span>
              </td>
              <td className="whitespace-nowrap">{day(r.date)}</td>
              <td className="mono">{r.commit}</td>
              <td className="num">
                {r.pass_rate ? `${percent(r.pass_rate.value)} ${percentRange(r.pass_rate)}` : "—"}
              </td>
              <td className="num">
                {r.tokens_per_answer != null ? count(Math.round(r.tokens_per_answer)) : "—"}
              </td>
              <td>
                {r.is_baseline ? (
                  <Mark tone="good" label="Baseline" />
                ) : r.verdict ? (
                  <GateMark verdict={r.verdict} />
                ) : (
                  <span className="muted">Not compared</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Scroll>
  );
}
