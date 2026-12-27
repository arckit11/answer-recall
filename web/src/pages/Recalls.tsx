import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { SearchBox, Segmented } from "../components/Controls";
import { Empty, Load } from "../components/States";
import { RulingMark } from "../components/Verdict";
import { get, type RecallRow, type Recalls as Data } from "../lib/api";
import { day, words } from "../lib/format";
import { Scroll } from "../components/Scroll";

export function Recalls() {
  const query = useQuery({ queryKey: ["recalls"], queryFn: () => get<Data>("/api/recalls") });
  return (
    <>
      <h1>Recalls</h1>
      <p className="muted">
        Saved answers that newer docs may have made wrong. Nothing is replaced until a person
        approves it.
      </p>
      <Load query={query} what="the recalls">
        {(data) => {
          const items = data.items ?? [];
          if (items.length === 0) return <Empty>{data.reason}</Empty>;
          return <Filtered items={items} />;
        }}
      </Load>
    </>
  );
}

type Decision = "all" | "waiting" | "approved" | "dismissed";

function Filtered({ items }: { items: RecallRow[] }) {
  const [text, setText] = useState("");
  const [decision, setDecision] = useState<Decision>("all");
  const wanted = text.trim().toLowerCase();
  const found = items.filter(
    (item) =>
      (decision === "all" || (item.decision ?? "waiting") === decision) &&
      `${item.question} ${item.page}`.toLowerCase().includes(wanted),
  );
  const tally = (d: Decision) => items.filter((i) => (i.decision ?? "waiting") === d).length;
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <SearchBox label="Find a recall" value={text} onChange={setText} />
        <Segmented
          label="Decision"
          value={decision}
          onChange={setDecision}
          options={[
            ["all", `All ${items.length}`],
            ["waiting", `Waiting ${tally("waiting")}`],
            ["approved", `Approved ${tally("approved")}`],
            ["dismissed", `Dismissed ${tally("dismissed")}`],
          ]}
        />
      </div>
      <p role="status" className="small muted">
        Showing {found.length} of {items.length} recalls.
      </p>
      {found.length === 0 ? (
        <Empty>No recall matches.</Empty>
      ) : (
            <Scroll label="Recalls table">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Verdict</th>
                    <th scope="col">Question</th>
                    <th scope="col">Page</th>
                    <th scope="col">Why it was checked</th>
                    <th scope="col">Docs</th>
                    <th scope="col">Decision</th>
                  </tr>
                </thead>
                <tbody>
                  {found.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <RulingMark verdict={item.verdict} />
                      </td>
                      <th scope="row">
                        <Link to={`/recalls/${item.id}`}>{item.question}</Link>
                      </th>
                      <td>{item.page}</td>
                      <td>{item.triggers.map(words).join(", ")}</td>
                      <td className="whitespace-nowrap">
                        {day(item.from_as_of)} → {day(item.to_as_of)}
                      </td>
                      <td>{item.decision ?? <span className="muted">Waiting</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Scroll>
      )}
    </>
  );
}
