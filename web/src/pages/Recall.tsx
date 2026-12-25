import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router";

import { Diff } from "../components/Diff";
import { Claims, Sources } from "../components/Evidence";
import { Load } from "../components/States";
import { RulingMark } from "../components/Verdict";
import { DEMO, get, post, type RecallDetail } from "../lib/api";
import { day, words } from "../lib/format";

export function Recall() {
  const { id = "" } = useParams();
  const query = useQuery({
    queryKey: ["recall", id],
    queryFn: () => get<RecallDetail>(`/api/recalls/${encodeURIComponent(id)}`),
  });
  return (
    <>
      <p className="small">
        <Link to="/recalls">All recalls</Link>
      </p>
      <Load query={query} what="this recall">
        {(data) => <Detail data={data} />}
      </Load>
    </>
  );
}

function Detail({ data }: { data: RecallDetail }) {
  const { row } = data;
  return (
    <>
      <p className="text-[17px]">
        <RulingMark verdict={row.verdict} />{" "}
        <span className="muted">
          Asked against {day(row.from_as_of)}, checked against {day(row.to_as_of)}
        </span>
      </p>
      <h1 className="font-serif">{row.question}</h1>
      <div className="grid gap-4 min-[900px]:grid-cols-2">
        <section aria-labelledby="answer">
          <h2 id="answer">Answer then → now</h2>
          <div className="panel">
            <Diff segments={data.answer} />
          </div>
          {!data.has_draft && (
            <p className="small muted">No corrected answer was drafted, so the old one is shown.</p>
          )}
        </section>
        <section aria-labelledby="docs">
          <h2 id="docs">Docs then → now</h2>
          <div className="panel">
            {data.docs.length > 0 ? (
              <Diff segments={data.docs} />
            ) : (
              <p className="muted">No text to compare.</p>
            )}
          </div>
        </section>
      </div>
      <p className="mt-4">
        <span className="font-semibold">Why:</span> {data.why}
        <span className="small muted block">Checked because: {row.triggers.map(words).join(", ")}.</span>
      </p>
      <Decide data={data} />
      {data.new_claims.length > 0 && (
        <>
          <h2>Proposed answer and its evidence</h2>
          <Claims claims={data.new_claims} />
        </>
      )}
      <h2>Earlier answer and what it quoted</h2>
      <Claims claims={data.old_claims} />
      {data.new_sources.length > 0 && (
        <>
          <h2>Current text that decided it</h2>
          <Sources sources={data.new_sources} />
        </>
      )}
    </>
  );
}

function Decide({ data }: { data: RecallDetail }) {
  const client = useQueryClient();
  const { row } = data;
  const mutation = useMutation({
    mutationFn: (decision: "approved" | "dismissed") =>
      post<RecallDetail>(`/api/recalls/${row.id}/decision`, { decision }),
    onSuccess: (updated) => {
      client.setQueryData(["recall", String(row.id)], updated);
      void client.invalidateQueries({ queryKey: ["recalls"] });
    },
  });
  if (row.decision) {
    return (
      <p role="status" className="panel font-semibold">
        {row.decision === "approved"
          ? "Correction approved. The earlier answer is kept in the ledger."
          : "Dismissed: the earlier answer still stands."}
      </p>
    );
  }
  if (DEMO) {
    return <p className="panel muted">Waiting for a decision. Decisions are made in the local app.</p>;
  }
  return (
    <div className="flex flex-wrap items-center gap-3">
      {data.has_draft && (
        <button
          type="button"
          className="button primary"
          disabled={mutation.isPending}
          onClick={() => mutation.mutate("approved")}
        >
          Approve correction
        </button>
      )}
      <button
        type="button"
        className="button"
        disabled={mutation.isPending}
        onClick={() => mutation.mutate("dismissed")}
      >
        Dismiss: still valid
      </button>
      {mutation.isError && (
        <p role="alert" className="text-strike">
          The decision was not saved: {mutation.error.message}
        </p>
      )}
    </div>
  );
}
