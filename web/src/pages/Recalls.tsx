import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Empty, Load } from "../components/States";
import { RulingMark } from "../components/Verdict";
import { get, type Recalls as Data } from "../lib/api";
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
          return (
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
                  {items.map((item) => (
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
          );
        }}
      </Load>
    </>
  );
}
