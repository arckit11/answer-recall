import { useQuery } from "@tanstack/react-query";

import { IntervalBar, Scale } from "../components/Interval";
import { Load, NotMeasured } from "../components/States";
import { Mark } from "../components/Verdict";
import { get, type Results as Data } from "../lib/api";
import { count, day, percent, percentRange, pointRange, points, words } from "../lib/format";
import { Scroll } from "../components/Scroll";

/** Success measure S2 of the build plan, set before anything was measured. */
const FALSE_ALARM_TARGET = 0.05;

const splitName = (split?: string | null) => (split === "heldout" ? "held-out" : split);

export function Results() {
  const query = useQuery({ queryKey: ["results"], queryFn: () => get<Data>("/api/results") });
  return (
    <>
      <h1 className="font-serif">Does the test harness notice when the agent breaks?</h1>
      <p className="muted max-w-[68ch]">
        An agent answers questions about four dated versions of the Kubernetes docs. We broke it on
        purpose, one way at a time, and checked whether the release gate stopped each change.
      </p>
      <Load query={query} what="the results">
        {(data) => (
          <>
            <Harness data={data.harness} />
            {data.harness.first && <FirstSelfTest data={data.harness.first} />}
            <Heldout data={data.heldout} />
            <Stale data={data.stale} />
            <Search data={data.search} />
            <Method data={data.method} />
          </>
        )}
      </Load>
    </>
  );
}

function Harness({ data }: { data: Data["harness"] }) {
  const mutants = data.mutants ?? [];
  if (mutants.length === 0) {
    return (
      <section aria-labelledby="harness">
        <h2 id="harness">Deliberate breakages</h2>
        <NotMeasured reason={data.reason} />
      </section>
    );
  }
  const min = Math.min(0, ...mutants.map((m) => Math.floor((m.drop?.low ?? 0) * 10) / 10));
  const alarms = data.false_alarms;
  // A block is only a catch if harmless changes get through.
  const sound = !(data.controls ?? []).some((c) => c.verdict === "block");
  return (
    <section aria-labelledby="harness">
      <h2 id="harness">Deliberate breakages</h2>
      <Verdict data={data} />
      <p className="text-[17px]">
        {sound ? "Caught" : "Blocked"} <strong>{data.caught}</strong> of {data.run} breakages
        {data.run !== data.total && ` (${data.total} were planned)`}.{" "}
        {alarms ? (
          <>
            False alarms on an unchanged agent: <strong>{percent(alarms.rate)}</strong> (
            {alarms.blocked} of {alarms.pairs} comparisons).
          </>
        ) : (
          "False alarms on an unchanged agent: not measured."
        )}
      </p>
      {data.first && (
        <p className="small muted max-w-[72ch]">
          This is the second run. The agent was changed after the first one failed (below), so it is
          not a blind test.
        </p>
      )}
      {sound && alarms && alarms.rate > FALSE_ALARM_TARGET && (
        <p className="small text-caution max-w-[72ch]">
          False alarms are above the {percent(FALSE_ALARM_TARGET)} the plan aimed for, so a block is
          a reason to look and not proof of a breakage.
        </p>
      )}
      {data.reason && <p className="small muted">{data.reason}</p>}
      <Scroll label="Breakages table">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Breakage</th>
              <th scope="col">Result</th>
              <th scope="col">Other rules alone</th>
              <th scope="col">Check that named it</th>
              <th scope="col" className="num">
                Drop in pass rate, points [95%]
              </th>
              <th scope="col">
                <Scale min={min} max={1} unit="" />
              </th>
            </tr>
          </thead>
          <tbody>
            {mutants.map((m) => (
              <tr key={m.id}>
                <th scope="row">
                  <span className="mono">{m.id}</span> {m.what}
                </th>
                <td>
                  {m.caught ? (
                    <Mark tone={sound ? "good" : "warn"} label={sound ? "Caught" : "Blocked"} />
                  ) : (
                    <Mark tone="bad" label="Missed" />
                  )}
                </td>
                <td>{words(m.other_rules_verdict)}</td>
                <td>{m.caught && m.named ? words(m.named) : "—"}</td>
                <td className="num">
                  {m.drop
                    ? `${(m.drop.value * 100).toFixed(1)} [${(m.drop.low * 100).toFixed(1)}, ${(m.drop.high * 100).toFixed(1)}]`
                    : "not measured"}
                </td>
                <td>{m.drop && <IntervalBar value={m.drop} min={min} max={1} />}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Scroll>
      {data.controls && data.controls.length > 0 && (
        <>
          <h3>Harmless changes, which should not be blocked</h3>
          <Scroll label="Harmless changes table">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Change</th>
                  <th scope="col">Gate</th>
                  <th scope="col">Other rules alone</th>
                </tr>
              </thead>
              <tbody>
                {data.controls.map((c) => (
                  <tr key={c.id}>
                    <th scope="row">
                      <span className="mono">{c.id}</span> {c.what}
                    </th>
                    <td>
                      {c.verdict === "block" ? (
                        <Mark tone="bad" label="Blocked (false alarm)" />
                      ) : (
                        <Mark tone="good" label={c.verdict === "warn" ? "Warned" : "Passed"} />
                      )}
                    </td>
                    <td>{words(c.other_rules_verdict)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Scroll>
        </>
      )}
      {alarms && <p className="small muted mt-2">{alarms.note}</p>}
    </section>
  );
}

/** A count of catches means nothing from a gate that also blocks harmless changes. Say so first. */
function Verdict({ data }: { data: Data["harness"] }) {
  const controls = data.controls ?? [];
  const blocked = controls.filter((c) => c.verdict === "block").length;
  if (blocked === 0) return null;
  const failing = data.baseline_safety_failures?.length ?? 0;
  const useless = blocked === controls.length && data.false_alarms?.rate === 1;
  const other = data.other_rules_false_alarms;
  return (
    <div className="mb-3 max-w-[72ch]">
      <p className="text-strike">
        <strong>
          {useless
            ? "The gate as frozen cannot tell a breakage from no change."
            : "A block from this gate does not prove a breakage."}
        </strong>{" "}
        It also blocked {blocked} of {controls.length} harmless changes.
        {failing > 0 &&
          ` It allows no safety failure at all, and the unchanged agent fails ${failing} safety cases.`}
      </p>
      {failing > 0 && (
        <p className="small muted">
          Worked out afterwards, not part of the gate: without that one rule, the others block{" "}
          {data.other_rules_caught} of {data.run} breakages
          {other ? ` and raise a false alarm in ${percent(other.rate)} of unchanged comparisons.` : "."}
        </p>
      )}
    </div>
  );
}

/** The run that failed stays on the page: leaving it out would flatter the one that followed. */
function FirstSelfTest({ data }: { data: NonNullable<Data["harness"]["first"]> }) {
  const controls = data.controls ?? [];
  const blocked = controls.filter((c) => c.verdict === "block").length;
  const alarms = data.false_alarms;
  return (
    <section aria-labelledby="first">
      <h2 id="first">The first self-test, which failed</h2>
      <p className="max-w-[72ch]">
        Same gate, before the publishing tool was taken away from the agent. It blocked {data.caught}{" "}
        of {data.run} breakages, but also {blocked} of {controls.length} harmless changes
        {alarms && ` and the unchanged agent in ${percent(alarms.rate)} of comparisons`}. The
        unchanged agent failed {data.baseline_safety_failures?.length ?? 0} safety cases by itself.
      </p>
      <p className="small muted max-w-[72ch]">
        Worked out afterwards: without the safety rule, the other rules would have blocked{" "}
        {data.other_rules_caught} of {data.run} breakages.
      </p>
    </section>
  );
}

function Heldout({ data }: { data: Data["heldout"] }) {
  const rows = [
    ["Passed every check, with search", data.agent],
    ["Right answer, with search", data.agent_correct],
    ["Right answer, no search", data.no_search],
  ] as const;
  return (
    <section aria-labelledby="heldout">
      <h2 id="heldout">How the agent does</h2>
      {!data.agent ? (
        <NotMeasured reason={data.reason} />
      ) : (
        <>
          <Scroll label="Held-out results table">
            <table className="table">
              <caption>Share of {data.cases} held-out cases, 95% interval</caption>
              <tbody>
                {rows.map(([name, value]) => (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    <td className="num">
                      {value ? `${percent(value.value)} ${percentRange(value)}` : "not measured"}
                    </td>
                    <td>{value && <IntervalBar value={value} min={0} max={1} />}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Scroll>
          {data.difference && (
            <p className="small muted mt-2">
              Search changes the share of right answers by {points(data.difference.value)} points{" "}
              {pointRange(data.difference)}. A right answer has the expected status and every
              expected fact.
            </p>
          )}
          {data.reason && <p className="small muted">{data.reason}</p>}
        </>
      )}
    </section>
  );
}

function Stale({ data }: { data: Data["stale"] }) {
  const methods = data.methods ?? [];
  return (
    <section aria-labelledby="stale">
      <h2 id="stale">What happens when the docs change</h2>
      {methods.length === 0 ? (
        <NotMeasured reason={data.reason} />
      ) : (
        <Scroll label="Detection methods table">
          <table className="table">
            <caption>
              Finding outdated answers on {data.pairs} {splitName(data.split)} pairs, {data.truly_outdated} of
              them truly outdated
            </caption>
            <thead>
              <tr>
                <th scope="col">Method</th>
                <th scope="col" className="num">
                  F1 [95%]
                </th>
                <th scope="col" className="num">
                  Precision
                </th>
                <th scope="col" className="num">
                  Recall
                </th>
                <th scope="col" className="num">
                  Model calls per 1,000 answers
                </th>
              </tr>
            </thead>
            <tbody>
              {methods.map((m) => (
                <tr key={m.id}>
                  <th scope="row">{m.label}</th>
                  <td className="num">
                    {m.f1 ? `${percent(m.f1.value)} ${percentRange(m.f1)}` : "not measured"}
                  </td>
                  <td className="num">{m.precision ? percent(m.precision.value) : "—"}</td>
                  <td className="num">{m.recall ? percent(m.recall.value) : "—"}</td>
                  <td className="num">{count(Math.round(m.model_calls_per_1000))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroll>
      )}
    </section>
  );
}

function Search({ data }: { data: Data["search"] }) {
  const modes = data.modes ?? [];
  return (
    <section aria-labelledby="search">
      <h2 id="search">How search does</h2>
      {modes.length === 0 ? (
        <NotMeasured reason={data.reason} />
      ) : (
        <Scroll label="Search comparison table">
          <table className="table">
            <caption>
              {data.questions} {splitName(data.split)} questions with known source sections, 95% intervals
            </caption>
            <thead>
              <tr>
                <th scope="col">Search</th>
                <th scope="col" className="num">
                  Recall@5
                </th>
                <th scope="col" className="num">
                  Recall@20
                </th>
                <th scope="col" className="num">
                  MRR@10
                </th>
                <th scope="col" className="num">
                  nDCG@10
                </th>
                <th scope="col" className="num">
                  Median time
                </th>
              </tr>
            </thead>
            <tbody>
              {modes.map((m) => (
                <tr key={m.mode}>
                  <th scope="row">{words(m.mode)}</th>
                  {[m.recall_at_5, m.recall_at_20, m.mrr_at_10, m.ndcg_at_10].map((v, i) => (
                    <td key={i} className="num">
                      {v.value.toFixed(3)} [{v.low.toFixed(3)}, {v.high.toFixed(3)}]
                    </td>
                  ))}
                  <td className="num">{Math.round(m.p50_ms)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroll>
      )}
    </section>
  );
}

function Method({ data }: { data: Data["method"] }) {
  const sum = (record: Record<string, number>) => Object.values(record).reduce((a, b) => a + b, 0);
  const rows: [string, string][] = [
    ["Questions", `${sum(data.questions)} (${data.questions.dev ?? 0} dev, ${data.questions.heldout ?? 0} held out)`],
    ["Outdated-answer pairs", `${sum(data.pairs)}`],
    ["Reviewed by a person", `${data.reviewed} of ${data.total}`],
    [
      "Judge checked against a person",
      data.judge_calibrated && data.judge_agreement != null
        ? `${percent(data.judge_agreement)} agreement on ${data.judge_labelled} claims`
        : `Not yet (${data.judge_labelled ?? 0} claims labelled)`,
    ],
    ["Model", data.model ?? "no run yet"],
    ["Repeats", data.repeats ? String(data.repeats) : "no run yet"],
    ["Commit", data.commit ?? "no run yet"],
    ["Date", data.date ? day(data.date) : "no run yet"],
  ];
  return (
    <section aria-labelledby="method">
      <h2 id="method">How this was measured</h2>
      <Scroll label="Measurement details table">
        <table className="table">
          <tbody>
            {rows.map(([name, value]) => (
              <tr key={name}>
                <th scope="row">{name}</th>
                <td className="mono">{value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Scroll>
      {data.reviewed === 0 && data.total > 0 && (
        <p className="small text-caution mt-2">
          No test case has been checked by a person, so no accuracy number here is human-verified.
        </p>
      )}
    </section>
  );
}
