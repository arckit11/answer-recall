// One client for both builds: the local app calls the API, the demo reads the same shapes from files.
import type { components } from "./api-types";

type S = components["schemas"];
export type Meta = S["Meta"];
export type Results = S["Results"];
export type Interval = S["Interval"];
export type Runs = S["Runs"];
export type RunRow = S["RunRow"];
export type RunDetail = S["RunDetail"];
export type CaseDetail = S["CaseDetail"];
export type Attempt = S["Attempt"];
export type Step = S["Step"];
export type Claim = S["Claim"];
export type Source = S["Source"];
export type Comparison = S["Comparison"];
export type Segment = S["Segment"];
export type Recalls = S["Recalls"];
export type RecallRow = S["RecallRow"];
export type RecallDetail = S["RecallDetail"];
export type Saved = S["Saved"];
export type SavedAnswer = S["SavedAnswer"];
export type ReviewQueue = S["ReviewQueue"];
export type ReviewItem = S["ReviewItem"];
export type ReviewAction = S["ReviewAction"];
export type JudgeQueue = S["JudgeQueue"];
export type JudgeItem = S["JudgeItem"];

export const DEMO = import.meta.env.VITE_DEMO === "1";

/** `/api/runs/x/cases/y` is saved as `data/runs/x/cases/y.json`. */
export function demoFile(path: string): string {
  const [route, query = ""] = path.split("?");
  let name = route.replace(/^\/api\//, "");
  if (name === "compare") {
    const values = new URLSearchParams(query);
    name = `compare/${values.get("a")}__${values.get("b")}`;
  }
  return `${import.meta.env.BASE_URL}data/${name}.json`;
}

async function failure(response: Response): Promise<Error> {
  let detail = `${response.status} ${response.statusText}`;
  try {
    const body = await response.json();
    if (typeof body.detail === "string") detail = body.detail;
  } catch {
    // The body was not JSON, so the status line is all there is to report.
  }
  return new Error(detail);
}

export async function get<T>(path: string): Promise<T> {
  const response = await fetch(DEMO ? demoFile(path) : path);
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

export async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "content-type": "application/json", "x-recall": "1" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

export type AskEvent =
  | { kind: "step"; text: string }
  | { kind: "answer"; answer: SavedAnswer }
  | { kind: "failed"; message: string };

/** Reads the server-sent events of a POST, which `EventSource` cannot send. */
export async function ask(
  question: string,
  snapshot: string,
  onEvent: (event: AskEvent) => void,
): Promise<void> {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "content-type": "application/json", "x-recall": "1" },
    body: JSON.stringify({ question, snapshot }),
  });
  if (!response.ok || !response.body) throw await failure(response);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    pending += value;
    const blocks = pending.split("\n\n");
    pending = blocks.pop() ?? "";
    for (const block of blocks) {
      const kind = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (!kind || data === undefined) continue;
      const parsed = JSON.parse(data);
      if (kind === "step") onEvent({ kind, text: parsed });
      else if (kind === "answer") onEvent({ kind, answer: parsed });
      else onEvent({ kind: "failed", message: String(parsed) });
    }
  }
}
