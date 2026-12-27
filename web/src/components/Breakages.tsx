import type { Results } from "../lib/api";
import { percent } from "../lib/format";
import { Mark, type Tone } from "./Verdict";

type Mutant = NonNullable<Results["harness"]["mutants"]>[number];

/** A catch from a gate that also blocks harmless changes is only a block. */
export function outcome(mutant: Mutant, sound: boolean): [Tone, string] {
  if (!mutant.caught) return ["bad", "Missed"];
  return sound ? ["good", "Caught"] : ["warn", "Blocked"];
}

/** Every breakage at a glance. Choosing one marks its row in the table. */
export function BreakageStrip({
  mutants,
  sound,
  selected,
  onSelect,
}: {
  mutants: Mutant[];
  sound: boolean;
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="strip" role="group" aria-label="Choose a breakage">
      {mutants.map((m) => {
        const [tone, label] = outcome(m, sound);
        return (
          <button
            key={m.id}
            type="button"
            title={m.what}
            aria-pressed={selected === m.id}
            onClick={() => onSelect(m.id)}
          >
            <span className="mono">{m.id}</span>
            <Mark tone={tone} label={label} />
          </button>
        );
      })}
    </div>
  );
}

/** How often an unchanged agent was blocked, against the target set before measuring. */
export function FalseAlarmMeter({ rate, target }: { rate: number; target: number }) {
  return (
    <div className="my-3 max-w-[72ch]">
      <div className="meter" aria-hidden="true">
        <span
          className={rate > target ? "meter-fill over" : "meter-fill"}
          style={{ width: percent(rate) }}
        />
        <span className="meter-target" style={{ left: percent(target) }} />
      </div>
      <p className="small muted mt-1 mb-0">
        Unchanged agent blocked in {percent(rate)} of comparisons. The mark is the {percent(target)}{" "}
        target.
      </p>
    </div>
  );
}
