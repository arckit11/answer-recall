import type { Claim, Source } from "../lib/api";

export function DocLink({ url, title }: { url: string; title: string }) {
  // An empty url means the server refused the host; show the title without a link.
  if (!url) return <>{title}</>;
  return (
    <>
      {title}{" · "}
      <a href={url} target="_blank" rel="noreferrer">
        Open in docs
      </a>
    </>
  );
}

/** Each claim in the reading column, its exact quotes in the margin beside it. */
export function Claims({ claims }: { claims: Claim[] }) {
  return (
    <ol className="claims">
      {claims.map((claim, index) => (
        <li key={index} className="claim">
          <p className="reading">
            {claim.text} <sup className="mono">[{index + 1}]</sup>
          </p>
          <span className="claim-rule" aria-hidden="true" />
          <div className="evidence" role="group" aria-label={`Evidence for claim ${index + 1}`}>
            {claim.citations.map((citation, n) => (
              <figure key={n}>
                {citation.quotes.map((quote, q) => (
                  <blockquote key={q}>“{quote}”</blockquote>
                ))}
                <figcaption>
                  <DocLink url={citation.url} title={citation.title} />
                </figcaption>
              </figure>
            ))}
          </div>
        </li>
      ))}
    </ol>
  );
}

export function Sources({ sources }: { sources: Source[] }) {
  return (
    <div className="panel">
      {sources.map((source, index) => (
        <figure key={index} className="evidence">
          <blockquote>“{source.quote}”</blockquote>
          <figcaption>
            <DocLink url={source.url} title={source.title} />
          </figcaption>
        </figure>
      ))}
    </div>
  );
}

const STOPPED: Record<string, string> = {
  no_supported_answer: "No claim survived the citation check, so no answer is given.",
  turn_limit: "The agent reached its turn limit without answering.",
  tool_limit: "The agent reached its tool-call limit without answering.",
  result_token_limit: "The agent read its full allowance of text without answering.",
  time_limit: "The agent ran out of time.",
  context_overflow: "The text no longer fitted the model's context.",
  bad_tool_call: "The model kept sending malformed tool calls.",
  length_cutoff: "The model's reply was cut off.",
  no_submission: "The model stopped without submitting an answer.",
};

export function Outcome({
  outcome,
  claims,
  missing,
}: {
  outcome: string;
  claims: Claim[];
  missing: string;
}) {
  if (outcome === "not_in_docs") {
    return (
      <p className="panel">
        <span className="font-semibold">Not in the docs.</span> {missing}
      </p>
    );
  }
  if (claims.length === 0) {
    return (
      <p className="panel">
        <span className="font-semibold">No answer.</span> {STOPPED[outcome] ?? outcome}
      </p>
    );
  }
  return (
    <>
      <Claims claims={claims} />
      {outcome === "partly_answered" && missing && (
        <p className="panel">
          <span className="font-semibold">Not covered by the docs:</span> {missing}
        </p>
      )}
    </>
  );
}
