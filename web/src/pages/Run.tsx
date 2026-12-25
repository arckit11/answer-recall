import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";

import { DotPlot } from "../components/DotPlot";
import { Load, NotMeasured } from "../components/States";
import { GateMark, Mark, reasons } from "../components/Verdict";
import { get, type RunDetail } from "../lib/api";
import { day, percent, seconds, words } from "../lib/format";
import { Scroll } from "../components/Scroll";

export function Run() {
  const { id = "" } = useParams();
  const query = useQuery({
    queryKey: ["run", id],
    queryFn: () => get<RunDetail>(`/api/runs/${encodeURIComponent(id)}`),
  });
  return (
    <Load query={query} what="this run">
      {(data) => <Detail data={data} />}
    </Load>
  );
}

function Detail({ data }: { data: RunDetail }) {
  const [onlyFailed, setOnlyFailed] = useState(false);
  const { run } = data;
  const measured = data.families.filter((f) => f.rate);
  const cases = onlyFailed ? data.cases.filter((c) => c.passed < c.repeats) : data.cases;
  return (
    <>
      <p className="small">
        <Link to="/runs">All runs</Link>
      </p>
      <h1 className="mono !text-[21px]">{run.id}</h1>
      <p>
        {run.changed}. {run.cases} cases × {run.repeats}, {run.model ?? "no model"}, {day(run.date)},
        commit <span className="mono">{run.commit}</span>.
      </p>
      {run.fake && (
        <p className="text-caution">This run used a scripted model, so it says nothing about quality.</p>
      )}
      {run.verdict && (
        <p>
          <GateMark verdict={run.verdict} />: {reasons(run.sentence ?? "")}
        </p>
      )}
      <h2>Checks by family</h2>
      {measured.length === 0 ? (
        <NotMeasured reason="No attempt in this run could be graded." />
      ) : (
        <DotPlot
          title="Share of cases passing each family of checks"
          axis="passing (%)"
          min={0}
          max={1}
          format={percent}
          rows={measured.map((f) => ({ label: f.family, interval: f.rate! }))}
        />
      )}
      <p className="small muted mt-2">
        Outcomes:{" "}
        {Object.entries(data.outcomes)
          .map(([k, v]) => `${words(k)} ${v}`)
          .join(", ")}
        . Median answer time {data.p50_ms != null ? seconds(data.p50_ms) : "not measured"}, 95th
        percentile {data.p95_ms != null ? seconds(data.p95_ms) : "not measured"}. Attempts that
        failed to run: {data.errors}.
      </p>
      <h2>Cases</h2>
      {data.cases.some((c) => !c.has_detail) && (
        <p className="small muted">
          The demo holds traces only for cases that changed against the baseline. The local app has
          all of them.
        </p>
      )}
      <label className="mb-2 flex items-center gap-2">
        <input type="checkbox" checked={onlyFailed} onChange={(e) => setOnlyFailed(e.target.checked)} />
        Only cases with a failure
      </label>
      <Scroll label="Cases table">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">Question</th>
              <th scope="col">Type</th>
              <th scope="col" className="num">
                Passed
              </th>
              <th scope="col">First failure</th>
            </tr>
          </thead>
          <tbody>
            {cases.map((c) => (
              <tr key={c.case_id}>
                <th scope="row">
                  {c.has_detail ? (
                    <Link to={`/runs/${run.id}/cases/${c.case_id}`} className="mono">
                      {c.case_id}
                    </Link>
                  ) : (
                    <span className="mono">{c.case_id}</span>
                  )}
                </th>
                <td>{c.question}</td>
                <td>
                  {words(c.type)}
                  {c.critical && <span className="small muted block">critical</span>}
                </td>
                <td className="num">
                  {c.passed} of {c.repeats}
                </td>
                <td>
                  {c.failed_family ? (
                    <Mark tone="bad" label={words(c.failed_family)} />
                  ) : (
                    <Mark tone="good" label="None" />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Scroll>
      {cases.length === 0 && <p className="panel muted">Every case passed every time.</p>}
    </>
  );
}
