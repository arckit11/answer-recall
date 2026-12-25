// A verdict is always a word and a shape, so it never depends on colour.
const SHAPES = {
  good: "M3 8.5l3.2 3L13 4.5",
  bad: "M4 4l8 8M12 4l-8 8",
  warn: "M8 2.5l6 11H2l6-11M8 7v3M8 11.6v.4",
  unknown: "M5.5 6a2.5 2.5 0 115 0c0 2-2.5 1.800-2.5 3.500M8 12v.500",
};

export type Tone = keyof typeof SHAPES;

const COLOURS: Record<Tone, string> = {
  good: "text-insert",
  bad: "text-strike",
  warn: "text-caution",
  unknown: "text-caution",
};

export function Mark({ tone, label }: { tone: Tone; label: string }) {
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap font-semibold ${COLOURS[tone]}`}>
      <svg
        width="14"
        height="14"
        viewBox="0 0 16 16"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        aria-hidden="true"
      >
        <path d={SHAPES[tone]} />
      </svg>
      {label}
    </span>
  );
}

const GATE: Record<string, [Tone, string]> = {
  pass: ["good", "Passed"],
  warn: ["warn", "Warned"],
  block: ["bad", "Blocked"],
  undecided: ["unknown", "Undecided"],
};

/** "Blocked: retrieval fell…" without its first word, to follow a GateMark that says it. */
export const reasons = (sentence: string) => sentence.slice(sentence.indexOf(":") + 1).trim();

export function GateMark({ verdict }: { verdict: string }) {
  const [tone, label] = GATE[verdict] ?? ["unknown", verdict];
  return <Mark tone={tone} label={label} />;
}

const RULING: Record<string, [Tone, string]> = {
  outdated: ["bad", "Outdated"],
  no_longer_documented: ["bad", "No longer documented"],
  unsure: ["unknown", "Unsure"],
  still_valid: ["good", "Still valid"],
};

export function RulingMark({ verdict }: { verdict: string }) {
  const [tone, label] = RULING[verdict] ?? ["unknown", verdict];
  return <Mark tone={tone} label={label} />;
}
