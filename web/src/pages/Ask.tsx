import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Outcome } from "../components/Evidence";
import { useMeta } from "../components/Layout";
import { Empty, Load } from "../components/States";
import { ask, get, type Meta, type Saved, type SavedAnswer } from "../lib/api";
import { day } from "../lib/format";

export function Ask() {
  const meta = useMeta();
  return (
    <>
      <h1>Ask the docs</h1>
      <Load query={meta} what="the settings">
        {(data) => (data.live.available ? <Live meta={data} /> : <FromSaved meta={data} />)}
      </Load>
    </>
  );
}

function Live({ meta }: { meta: Meta }) {
  const [question, setQuestion] = useState("");
  const [snapshot, setSnapshot] = useState(meta.snapshots.at(-1)?.id ?? "");
  const [steps, setSteps] = useState<string[]>([]);
  const [answer, setAnswer] = useState<SavedAnswer | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setAnswer(null);
    setSteps([]);
    try {
      await ask(question, snapshot, (e) => {
        if (e.kind === "step") setSteps((all) => [...all, e.text]);
        else if (e.kind === "answer") setAnswer(e.answer);
        else setError(e.message);
      });
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p className="muted">
        Live answers come from {meta.live.model} on this computer. The published results come from
        the larger model, {meta.published_model}.
      </p>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-60 flex-1 flex-col">
          Question
          <input
            className="field"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            minLength={3}
            maxLength={500}
            required
          />
        </label>
        <label className="flex flex-col">
          Docs as of
          <select className="field" value={snapshot} onChange={(e) => setSnapshot(e.target.value)}>
            {meta.snapshots.map((s) => (
              <option key={s.id} value={s.id}>
                {day(s.as_of)}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="button primary" disabled={busy}>
          {busy ? "Working…" : "Ask"}
        </button>
      </form>
      <div aria-live="polite">
        {busy && (
          <ol className="mt-4">
            {steps.length === 0 && <li className="muted">Reading the question…</li>}
            {steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ol>
        )}
        {error && (
          <p role="alert" className="panel text-strike mt-4">
            The answer could not be produced: {error}
          </p>
        )}
        {answer && <Answered answer={answer} saved={false} />}
      </div>
      <div className="mt-4">
        {!busy && !answer && !error && (
          <Empty>Ask something about Pods, Services or storage.</Empty>
        )}
      </div>
    </>
  );
}

function FromSaved({ meta }: { meta: Meta }) {
  const query = useQuery({ queryKey: ["saved"], queryFn: () => get<Saved>("/api/saved") });
  const [chosen, setChosen] = useState("");
  return (
    <>
      <p className="panel">
        <span className="font-semibold">Live asking is off.</span> {meta.live.reason}
      </p>
      <Load query={query} what="the saved answers">
        {(data) => {
          const answers = data.answers ?? [];
          if (answers.length === 0) return <Empty>{data.reason ?? "No saved answer yet."}</Empty>;
          const answer = answers.find((a) => a.id === chosen) ?? answers[0];
          return (
            <>
              <label className="flex flex-col">
                Saved question
                <select
                  className="field w-full max-w-3xl"
                  value={answer.id}
                  onChange={(e) => setChosen(e.target.value)}
                >
                  {answers.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.question}
                    </option>
                  ))}
                </select>
              </label>
              <Answered answer={answer} saved />
            </>
          );
        }}
      </Load>
    </>
  );
}

function Answered({ answer, saved }: { answer: SavedAnswer; saved: boolean }) {
  return (
    <section aria-label="Answer" className="mt-4">
      <h2>{answer.question}</h2>
      <p className="small muted">
        {saved ? `Saved answer from ${day(answer.saved_on)}` : "Live answer"} · {answer.model} · docs
        as of {day(answer.as_of)}
      </p>
      <Outcome outcome={answer.outcome} claims={answer.claims} missing={answer.missing} />
      <details className="mt-3">
        <summary className="cursor-pointer">
          How it got here: {answer.searches} {answer.searches === 1 ? "search" : "searches"},{" "}
          {answer.opened} {answer.opened === 1 ? "section" : "sections"} opened, {answer.seconds} s
        </summary>
        <ul>
          {answer.searched_for.map((text, i) => (
            <li key={i}>Searched for “{text}”</li>
          ))}
        </ul>
      </details>
    </section>
  );
}
