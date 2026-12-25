import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";

import { Outcome, Sources } from "../components/Evidence";
import { Empty, Load } from "../components/States";
import { Trace } from "../components/Trace";
import { Mark } from "../components/Verdict";
import { get, type Attempt, type CaseDetail } from "../lib/api";
import { count, seconds, words } from "../lib/format";
import { Scroll } from "../components/Scroll";

export function Case() {
  const { id = "", caseId = "" } = useParams();
  const query = useQuery({
    queryKey: ["case", id, caseId],
    queryFn: () =>
      get<CaseDetail>(`/api/runs/${encodeURIComponent(id)}/cases/${encodeURIComponent(caseId)}`),
  });
  return (
    <Load query={query} what="this case">
      {(data) => <Detail key={`${id}/${caseId}`} data={data} />}
    </Load>
  );
}

function Detail({ data }: { data: CaseDetail }) {
  // Open on the first failing repeat, which is what a reader came to see.
  const [repeat, setRepeat] = useState(
    () => (data.attempts.find((a) => !a.passed) ?? data.attempts[0]).repeat,
  );
  const [side, setSide] = useState(false);
  const attempt = data.attempts.find((a) => a.repeat === repeat) ?? data.attempts[0];
  const baseline = data.baseline.find((a) => a.repeat === repeat) ?? data.baseline[0];
  return (
    <>
      <p className="small">
        <Link to={`/runs/${data.run_id}`}>Back to run {data.run_id}</Link>
      </p>
      <p className="mono muted">
        {data.case_id} · {words(data.type)}
        {data.critical && " · critical"}
      </p>
      <h1 className="font-serif">{data.question}</h1>
      <p>Expected: {data.expected_status.map(words).join(" or ")}.</p>
      {data.expected_facts.length > 0 && (
        <ul>
          {data.expected_facts.map((fact) => (
            <li key={fact}>{fact}</li>
          ))}
        </ul>
      )}
      {data.gold.length > 0 && (
        <details>
          <summary className="cursor-pointer">Source text for the expected answer</summary>
          <Sources sources={data.gold} />
        </details>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2" role="group" aria-label="Repeat">
        {data.attempts.map((a) => (
          <button
            key={a.repeat}
            type="button"
            className="button"
            aria-pressed={a.repeat === attempt.repeat}
            onClick={() => setRepeat(a.repeat)}
          >
            Repeat {a.repeat}: {a.passed ? "passed" : "failed"}
          </button>
        ))}
        {baseline && (
          <button type="button" className="button" aria-pressed={side} onClick={() => setSide(!side)}>
            Show the baseline beside it
          </button>
        )}
      </div>

      {side && baseline ? (
        <div className="grid gap-6 min-[1100px]:grid-cols-2">
          <One title={`This run (${data.run_id})`} attempt={attempt} />
          <One title={`Baseline (${data.baseline_id})`} attempt={baseline} />
        </div>
      ) : (
        <One title="Answer" attempt={attempt} />
      )}
    </>
  );
}

function One({ title, attempt }: { title: string; attempt: Attempt }) {
  return (
    <section aria-label={title} className="min-w-0">
      <h2>{title}</h2>
      <p>
        {attempt.passed ? (
          <Mark tone="good" label="Passed every check" />
        ) : (
          <Mark tone="bad" label={`Failed: ${words(attempt.failed_family ?? "did not run")}`} />
        )}{" "}
        <span className="mono muted">
          {seconds(attempt.latency_ms)} · {count(attempt.tokens)} tokens
        </span>
      </p>
      {attempt.error ? (
        <Empty>This attempt did not run: {attempt.error}</Empty>
      ) : (
        <Outcome outcome={attempt.outcome} claims={attempt.claims} missing={attempt.missing} />
      )}
      {attempt.grades.length > 0 && (
        <>
          <h3>Checks</h3>
          <Scroll label={`${title}: checks`}>
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Check</th>
                  <th scope="col">Result</th>
                  <th scope="col">Reason</th>
                </tr>
              </thead>
              <tbody>
                {attempt.grades.map((g) => (
                  <tr key={g.grader}>
                    <th scope="row">
                      {words(g.grader)}
                      <span className="small muted block font-normal">
                        {g.family}, by {g.method}
                      </span>
                    </th>
                    <td>
                      {g.passed ? <Mark tone="good" label="Pass" /> : <Mark tone="bad" label="Fail" />}
                    </td>
                    <td>{g.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Scroll>
        </>
      )}
      <h3>Trace</h3>
      <Trace key={attempt.repeat} attempt={attempt} />
    </section>
  );
}
