import { useState } from "react";

import type { Attempt, Step } from "../lib/api";
import { seconds } from "../lib/format";

/** The step to open first: the one with an error, or else the one the failed check points at. */
export function failingStep(attempt: Attempt): number | null {
  if (attempt.passed) return null;
  const errored = attempt.steps.find((s) => s.error);
  if (errored) return errored.n;
  const by = (test: (s: Step) => boolean) => attempt.steps.find(test)?.n ?? null;
  if (attempt.failed_family === "retrieval") return by((s) => s.name === "search_docs");
  if (attempt.failed_family === "policy") {
    return by((s) => s.kind === "tool" && !["search_docs", "open_section"].includes(s.name));
  }
  return by((s) => s.name === "submit_answer") ?? attempt.steps.at(-1)?.n ?? null;
}

const KINDS: Record<string, string> = { model: "Model", tool: "Tool", check: "Check" };

export function Trace({ attempt }: { attempt: Attempt }) {
  const failing = failingStep(attempt);
  // null until asked: only the failing step is open.
  const [all, setAll] = useState<boolean | null>(null);
  const longest = Math.max(1, ...attempt.steps.map((s) => s.latency_ms ?? 0));
  if (attempt.steps.length === 0) return <p className="muted">No steps were recorded.</p>;
  return (
    <>
    <button type="button" className="button small mb-2" onClick={() => setAll(!all)}>
      {all ? "Collapse all steps" : "Expand all steps"}
    </button>
    <p className="small muted">The bar under each step is its time against the slowest step.</p>
    <ol className="list-none p-0">
      {attempt.steps.map((step) => (
        <li key={step.n} className="border-b border-line bg-surface px-3 py-2">
          <details key={String(all)} open={all ?? step.n === failing}>
            <summary className="cursor-pointer">
              <span className="mono">{step.n}.</span> {KINDS[step.kind] ?? step.kind}: {step.name}
              <span className="mono muted">
                {" "}
                {seconds(step.latency_ms ?? 0)}
                {step.input_tokens != null &&
                  ` · ${step.input_tokens} in, ${step.output_tokens ?? 0} out`}
              </span>
              {step.n === failing && (
                <span className="font-semibold text-strike"> · First failing step</span>
              )}
            </summary>
            {step.error && <p className="text-strike">Error: {step.error}</p>}
            {step.input && (
              <>
                <p className="small muted">Input</p>
                <pre className="pre" tabIndex={0}>
                  {step.input}
                </pre>
              </>
            )}
            {step.output && (
              <>
                <p className="small muted">Output</p>
                <pre className="pre" tabIndex={0}>
                  {step.output}
                </pre>
              </>
            )}
          </details>
          <span className="timing" aria-hidden="true">
            <span style={{ width: `${((step.latency_ms ?? 0) / longest) * 100}%` }} />
          </span>
        </li>
      ))}
    </ol>
    </>
  );
}
