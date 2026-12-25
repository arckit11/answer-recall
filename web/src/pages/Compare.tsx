import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";

import { DotPlot } from "../components/DotPlot";
import { Empty, Load } from "../components/States";
import { GateMark, reasons } from "../components/Verdict";
import { get, type Comparison } from "../lib/api";
import { points } from "../lib/format";

export function Compare() {
  const [params] = useSearchParams();
  const a = params.get("a") ?? "";
  const b = params.get("b") ?? "";
  const query = useQuery({
    queryKey: ["compare", a, b],
    queryFn: () => get<Comparison>(`/api/compare?${new URLSearchParams({ a, b })}`),
    enabled: Boolean(a && b),
  });
  return (
    <>
      <p className="small">
        <Link to="/runs">All runs</Link>
      </p>
      <h1>Comparison</h1>
      {!a || !b ? (
        <Empty>Choose two runs on the Runs page.</Empty>
      ) : (
        <Load query={query} what="the comparison">
          {(data) => <Detail data={data} />}
        </Load>
      )}
    </>
  );
}

function Detail({ data }: { data: Comparison }) {
  const widest = Math.max(0.2, ...data.deltas.flatMap((d) => [Math.abs(d.change.low), Math.abs(d.change.high)]));
  // The same distance each side of zero, in tens of points, so neither direction looks bigger.
  const limit = Math.ceil(widest * 10) / 10;
  return (
    <>
      <p className="text-[17px]">
        <GateMark verdict={data.verdict} />: {reasons(data.sentence)}
      </p>
      <p className="small muted">
        <span className="mono">{data.b}</span> against <span className="mono">{data.a}</span> on{" "}
        {data.cases} shared cases.
        {data.token_ratio != null && ` Tokens per answer: ${data.token_ratio.toFixed(2)} times.`}
      </p>
      {data.deltas.length > 0 && (
        <DotPlot
          title="Change in pass rate by family of checks (below zero is worse)"
          axis="change (points)"
          min={-limit}
          max={limit}
          format={points}
          rows={data.deltas.map((d) => ({ label: d.family, interval: d.change }))}
        />
      )}
      <Flips title="Cases that now always fail" run={data.b} flips={data.now_failing} />
      <Flips title="Cases that now always pass" run={data.b} flips={data.now_passing} />
    </>
  );
}

function Flips({ title, run, flips }: { title: string; run: string; flips: Comparison["now_failing"] }) {
  return (
    <>
      <h2>
        {title} ({flips.length})
      </h2>
      {flips.length === 0 ? (
        <p className="muted">None.</p>
      ) : (
        <ul>
          {flips.map((f) => (
            <li key={f.case_id}>
              {f.has_detail ? (
                <Link to={`/runs/${run}/cases/${f.case_id}`} className="mono">
                  {f.case_id}
                </Link>
              ) : (
                <span className="mono">{f.case_id}</span>
              )}{" "}
              {f.question}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
