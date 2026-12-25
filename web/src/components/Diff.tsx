import type { Segment } from "../lib/api";

/** Removed text is struck and added text underlined, each announced to screen readers. */
export function Diff({ segments }: { segments: Segment[] }) {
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
