import type { Segment } from "../lib/api";

export type View = "changes" | "before" | "after";

/** Removed text is struck and added text underlined, each announced to screen readers. */
export function Diff({ segments, view = "changes" }: { segments: Segment[]; view?: View }) {
  if (view !== "changes") {
    const dropped = view === "before" ? "ins" : "del";
    const text = segments
      .filter((segment) => segment.op !== dropped)
      .map((segment) => segment.text.trim())
      .join(" ")
      .trim();
    return <p className="reading">{text || <span className="muted">No text recorded for this version.</span>}</p>;
  }
  return (
    <p className="reading correction">
      {segments.map((segment, index) => {
        if (segment.op === "same") return <span key={index}>{segment.text}</span>;
        const Tag = segment.op === "del" ? "del" : "ins";
        return (
          <span key={index}>
            <Tag>
              <span className="sr-only">{segment.op === "del" ? "removed: " : "added: "}</span>
              {segment.text.trim()}
            </Tag>{" "}
          </span>
        );
      })}
    </p>
  );
}
