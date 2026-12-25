import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";

import { Empty, Load } from "../components/States";
import { Mark } from "../components/Verdict";
import {
  get,
  post,
  type JudgeQueue,
  type ReviewAction,
  type ReviewItem,
  type ReviewQueue,
} from "../lib/api";
import { words } from "../lib/format";

type Action = ReviewAction["action"];

export function Review() {
  const [tab, setTab] = useState<"cases" | "judge">("cases");
  const [name, setName] = useState(() => localStorage.getItem("reviewer") ?? "");
  const rename = (value: string) => {
    localStorage.setItem("reviewer", value);
    setName(value);
  };
  return (
    <>
      <h1>Review</h1>
      <p className="muted">
        Your decisions are saved to the test files with your name and the time. Only this screen can
        mark a case reviewed.
      </p>
      <label className="flex max-w-sm flex-col">
        Your name
        <input className="field" value={name} onChange={(e) => rename(e.target.value)} />
      </label>
      <div className="mt-4 flex gap-2" role="group" aria-label="What to review">
        <button type="button" className="button" aria-pressed={tab === "cases"} onClick={() => setTab("cases")}>
          Test cases
        </button>
        <button type="button" className="button" aria-pressed={tab === "judge"} onClick={() => setTab("judge")}>
          Judge verdicts
        </button>
      </div>
      {tab === "cases" ? <Cases name={name.trim()} /> : <Judge name={name.trim()} />}
    </>
  );
}

/** Single-key shortcuts, which must not fire while someone is typing. */
function useKeys(handlers: Record<string, () => void>) {
  useEffect(() => {
    const listen = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      const run = handlers[event.key.length === 1 ? event.key.toLowerCase() : event.key];
      if (!run) return;
      event.preventDefault();
      run();
    };
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  });
}

function Cases({ name }: { name: string }) {
  const [split, setSplit] = useState("heldout");
  const query = useQuery({
    queryKey: ["review", split],
    queryFn: () => get<ReviewQueue>(`/api/review/cases?split=${split}`),
  });
  return (
    <>
      <label className="mt-4 flex max-w-sm flex-col">
        Set
        <select className="field" value={split} onChange={(e) => setSplit(e.target.value)}>
          <option value="heldout">Held out (review these first)</option>
          <option value="dev">Dev</option>
        </select>
      </label>
      <Load query={query} what="the cases">
        {(data) =>
          data.items.length === 0 ? (
            <Empty>There are no cases in this set yet.</Empty>
          ) : (
            <Queue key={split} data={data} name={name} />
          )
        }
      </Load>
    </>
  );
}

function Queue({ data, name }: { data: ReviewQueue; name: string }) {
  const client = useQueryClient();
  const [index, setIndex] = useState(() =>
    Math.max(data.items.findIndex((i) => i.status === "unreviewed"), 0),
  );
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState("");
  const item = data.items[Math.min(index, data.items.length - 1)];
  const move = (by: number) => {
    setEditing(false);
    setNotice("");
    setIndex((i) => Math.min(Math.max(i + by, 0), data.items.length - 1));
  };
  const save = useMutation({
    mutationFn: (body: ReviewAction) => post(`/api/review/cases/${item.id}`, body),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["review"] });
      move(1);
    },
  });
  const act = (action: Action, question?: string, facts?: string[]) => {
    if (!name) return setNotice("Enter your name first, so the decision can be signed.");
    if (save.isPending) return;
    save.mutate({ action, by: name, question, facts });
  };
  useKeys(
    editing
      ? {}
      : {
          a: () => act("accept"),
          e: () => setEditing(true),
          r: () => act("reject"),
          u: () => act("unsure"),
          ArrowLeft: () => move(-1),
          ArrowRight: () => move(1),
        },
  );

  return (
    <section aria-label="Case to review" className="mt-4">
      <p role="status">
        {data.done} of {data.total} decided. Showing {index + 1} of {data.total}.
      </p>
      <progress className="w-full max-w-xl" value={data.done} max={data.total} aria-label="Reviewed" />
      <p className="mono muted">
        {item.id} · {item.kind} · {words(item.type)} ·{" "}
        {item.status === "unreviewed" ? (
          <Mark tone="warn" label="Not reviewed" />
        ) : (
          `${item.status} by ${item.by}`
        )}
      </p>
      {editing ? (
        <Edit item={item} onSave={(q, f) => act("edit", q, f)} onCancel={() => setEditing(false)} />
      ) : (
        <>
          <h2 className="font-serif">{item.question}</h2>
          <p>Expected: {words(item.expected)}.</p>
          <ul>
            {item.facts.map((fact) => (
              <li key={fact}>{fact}</li>
            ))}
          </ul>
        </>
      )}
      {item.sources.map((source) => (
        <article key={`${source.label}${source.title}`} className="mt-4">
          <h3>
            {source.label && <span className="muted">{source.label}: </span>}
            {source.url ? (
              <a href={source.url} target="_blank" rel="noreferrer">
                {source.title}
              </a>
            ) : (
              source.title
            )}
          </h3>
          <div className="source-text" tabIndex={0} role="region" aria-label={source.title}>
            {highlight(source.text, source.quotes)}
          </div>
        </article>
      ))}
      {item.sources.length === 0 && (
        <p className="panel muted">This case has no source section: the docs should not answer it.</p>
      )}
      <div className="bottom-0 mt-4 flex min-[720px]:sticky flex-wrap items-center gap-2 border-t border-line bg-bg py-3">
        {!editing && (
          <>
            <button type="button" className="button primary" onClick={() => act("accept")}>
              Accept (A)
            </button>
            <button type="button" className="button" onClick={() => setEditing(true)}>
              Edit (E)
            </button>
            <button type="button" className="button" onClick={() => act("reject")}>
              Reject (R)
            </button>
            <button type="button" className="button" onClick={() => act("unsure")}>
              Unsure (U)
            </button>
          </>
        )}
        <button type="button" className="button" onClick={() => move(-1)} disabled={index === 0}>
          ← Previous
        </button>
        <button
          type="button"
          className="button"
          onClick={() => move(1)}
          disabled={index >= data.items.length - 1}
        >
          Next →
        </button>
        {(notice || save.isError) && (
          <p role="alert" className="text-strike m-0">
            {notice || `Not saved: ${save.error?.message}`}
          </p>
        )}
      </div>
    </section>
  );
}

function highlight(text: string, quotes: string[]): ReactNode[] {
  const spans = quotes
    .map((q) => [text.indexOf(q), text.indexOf(q) + q.length] as const)
    .filter(([start]) => start >= 0)
    .sort((a, b) => a[0] - b[0]);
  const out: ReactNode[] = [];
  let done = 0;
  for (const [start, end] of spans) {
    if (start < done) continue;
    out.push(text.slice(done, start), <mark key={start}>{text.slice(start, end)}</mark>);
    done = end;
  }
  out.push(text.slice(done));
  return out;
}

function Edit({
  item,
  onSave,
  onCancel,
}: {
  item: ReviewItem;
  onSave: (question: string, facts?: string[]) => void;
  onCancel: () => void;
}) {
  const [question, setQuestion] = useState(item.question);
  const [facts, setFacts] = useState(item.facts);
  return (
    <form
      className="flex max-w-3xl flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        // A pair's lines are derived from two answers, so only its question is editable here.
        onSave(question, item.kind === "question" ? facts : undefined);
      }}
    >
      <label className="flex flex-col">
        Question
        <textarea className="field" rows={2} value={question} onChange={(e) => setQuestion(e.target.value)} required />
      </label>
      {item.kind === "question" &&
        facts.map((fact, i) => (
          <label key={i} className="flex flex-col">
            Fact {i + 1}
            <input
              className="field"
              value={fact}
              onChange={(e) => setFacts(facts.map((f, n) => (n === i ? e.target.value : f)))}
              required
            />
          </label>
        ))}
      <div className="flex gap-2">
        <button type="submit" className="button primary">
          Save and accept
        </button>
        <button type="button" className="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Judge({ name }: { name: string }) {
  const query = useQuery({ queryKey: ["judge"], queryFn: () => get<JudgeQueue>("/api/review/judge") });
  return (
    <Load query={query} what="the claims">
      {(data) =>
        data.items.length === 0 ? (
          <Empty>No judged claim has been exported yet. Run `recall eval calibrate`.</Empty>
        ) : (
          <Claim data={data} name={name} />
        )
      }
    </Load>
  );
}

function Claim({ data, name }: { data: JudgeQueue; name: string }) {
  const client = useQueryClient();
  const [index, setIndex] = useState(() => Math.max(data.items.findIndex((i) => !i.human), 0));
  const [notice, setNotice] = useState("");
  const item = data.items[Math.min(index, data.items.length - 1)];
  const save = useMutation({
    mutationFn: (label: string) => post("/api/review/judge", { id: item.id, label, by: name }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["judge"] }),
  });
  const label = (value: string) => {
    if (!name) return setNotice("Enter your name first, so the label can be signed.");
    setNotice("");
    save.mutate(value);
  };
  const move = (by: number) => {
    setNotice("");
    setIndex((i) => Math.min(Math.max(i + by, 0), data.items.length - 1));
  };
  useKeys({ ArrowLeft: () => move(-1), ArrowRight: () => move(1) });
  return (
    <section aria-label="Claim to label" className="mt-4">
      <p role="status">
        {data.done} of {data.total} labelled. Showing {index + 1} of {data.total}.
      </p>
      <p className="muted">Question: {item.question}</p>
      <h2 className="font-serif">{item.claim}</h2>
      <p>Do these quotes support the claim?</p>
      <div className="panel">
        {item.quotes.map((q, i) => (
          <blockquote key={i} className="reading">
            “{q}”
          </blockquote>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {["yes", "no", "unclear"].map((value) => (
          <button
            key={value}
            type="button"
            className="button"
            aria-pressed={item.human === value}
            disabled={save.isPending}
            onClick={() => label(value)}
          >
            {value === "yes" ? "Yes" : value === "no" ? "No" : "Unclear"}
          </button>
        ))}
        <button type="button" className="button" onClick={() => move(-1)} disabled={index === 0}>
          ← Previous
        </button>
        <button type="button" className="button" onClick={() => move(1)} disabled={index >= data.items.length - 1}>
          Next →
        </button>
      </div>
      {item.judge && (
        <p className="mt-3">
          The judge said <strong>{item.judge}</strong>
          {item.judge === item.human ? ", the same as you." : ", not what you said."}
        </p>
      )}
      {(notice || save.isError) && (
        <p role="alert" className="text-strike">
          {notice || `Not saved: ${save.error?.message}`}
        </p>
      )}
    </section>
  );
}
