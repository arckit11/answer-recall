// Records the demo video by driving the real app: `make video`.
//
// The app is served against a temporary copy of the database, because the tour asks a question and
// approves a correction. It never presses a button on the review screen, which writes to datasets/.
// Figures in the captions are read from the app's API, which reads them from reports/.
import { execFileSync, spawn } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const OUT = join(ROOT, "docs/demo/answer-recall-demo.mp4");
const PORT = 8013;
const BASE = `http://127.0.0.1:${PORT}`;
const SIZE = { width: 1280, height: 720 };
const QUESTION = "What happens to a Pod that uses more memory than its limit?";

const work = mkdtempSync(join(tmpdir(), "answer-recall-demo-"));
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

function startApp() {
  const database = join(ROOT, "data/recall.db");
  if (!existsSync(database)) throw new Error("no data/recall.db: run `uv run recall ingest` first");
  copyFileSync(database, join(work, "recall.db"));
  const code = [
    "import uvicorn",
    "from recall.api.main import create_app",
    `uvicorn.run(create_app(), host="127.0.0.1", port=${PORT}, log_level="warning")`,
  ].join("\n");
  return spawn(join(ROOT, ".venv/bin/python"), ["-c", code], {
    cwd: ROOT,
    env: { ...process.env, RECALL_DB: join(work, "recall.db") },
    stdio: ["ignore", "inherit", "inherit"],
  });
}

async function api(path) {
  const reply = await fetch(BASE + path);
  if (!reply.ok) throw new Error(`${path} answered ${reply.status}`);
  return reply.json();
}

async function waitForApp(server) {
  for (let i = 0; i < 60; i++) {
    if (server.exitCode !== null) throw new Error(`the app stopped; is port ${PORT} taken?`);
    try {
      return await api("/api/meta");
    } catch {
      await sleep(500);
    }
  }
  throw new Error("the app did not start");
}

// --- drawing on the page -------------------------------------------------------------------------

/** A pointer that can be seen in the recording; a headless browser draws none. */
function pointer() {
  addEventListener("DOMContentLoaded", () => {
    const dot = document.createElement("div");
    dot.style.cssText =
      "position:fixed;z-index:99999;width:18px;height:18px;margin:-9px;border-radius:50%;" +
      "background:rgba(59,79,196,.35);border:2px solid #3b4fc4;pointer-events:none;" +
      "left:-40px;top:-40px;transition:transform .12s";
    document.body.append(dot);
    addEventListener("mousemove", (e) => {
      dot.style.left = `${e.clientX}px`;
      dot.style.top = `${e.clientY}px`;
    });
    addEventListener("mousedown", () => (dot.style.transform = "scale(1.9)"));
    addEventListener("mouseup", () => (dot.style.transform = "scale(1)"));
  });
}

async function caption(page, text, { top = false } = {}) {
  await page.evaluate(
    ([text, top]) => {
      let box = document.getElementById("demo-caption");
      if (!box) {
        box = document.createElement("div");
        box.id = "demo-caption";
        document.body.append(box);
        document.body.style.paddingBottom = "140px";
      }
      box.style.cssText =
        "position:fixed;z-index:99998;left:50%;transform:translateX(-50%);width:max-content;" +
        "max-width:1080px;padding:14px 24px;border-radius:10px;background:rgba(17,22,33,.94);" +
        "color:#fff;font:500 21px/1.45 'IBM Plex Sans',sans-serif;text-align:center;" +
        `pointer-events:none;${top ? "top:70px" : "bottom:22px"}`;
      box.textContent = text;
    },
    [text, top],
  );
}

async function card(page, title, lines, ms, { keep = false } = {}) {
  await page.evaluate(
    ([title, lines]) => {
      document.getElementById("demo-caption")?.remove();
      const box = document.createElement("div");
      box.id = "demo-card";
      box.style.cssText =
        "position:fixed;inset:0;z-index:100000;display:flex;flex-direction:column;" +
        "align-items:center;justify-content:center;gap:18px;padding:0 120px;text-align:center;" +
        "background:#111621;color:#fff;font:400 24px/1.5 'IBM Plex Sans',sans-serif";
      const head = document.createElement("h1");
      head.textContent = title;
      head.style.cssText = "font:600 52px/1.2 'Source Serif 4',serif;margin:0 0 12px;color:#fff";
      box.append(head);
      for (const line of lines) {
        const p = document.createElement("p");
        p.textContent = line;
        p.style.margin = "0";
        box.append(p);
      }
      document.body.append(box);
    },
    [title, lines],
  );
  await sleep(ms);
  if (!keep) await page.evaluate(() => document.getElementById("demo-card")?.remove());
}

async function scrollTo(page, target, ms = 1400) {
  const y =
    typeof target === "number"
      ? target
      : await target.evaluate((el) => el.getBoundingClientRect().top + scrollY - 90);
  await page.evaluate(
    ([y, ms]) =>
      new Promise((done) => {
        const from = scrollY;
        const to = Math.max(0, Math.min(y, document.body.scrollHeight - innerHeight));
        const start = performance.now();
        const step = (now) => {
          const t = Math.min(1, (now - start) / ms);
          scrollTo(0, from + (to - from) * (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2));
          if (t < 1) requestAnimationFrame(step);
          else done();
        };
        requestAnimationFrame(step);
      }),
    [y, ms],
  );
}

async function click(page, locator) {
  await locator.scrollIntoViewIfNeeded();
  const box = await locator.boundingBox();
  await page.mouse.move(box.x + Math.min(box.width / 2, 60), box.y + box.height / 2, { steps: 28 });
  await sleep(350);
  await page.mouse.down();
  await sleep(120);
  await page.mouse.up();
}

const nav = (page, name) =>
  click(page, page.getByRole("navigation").getByRole("link", { name, exact: true }));

// --- the tour ------------------------------------------------------------------------------------

async function tour(page, meta, results) {
  const { harness, heldout, stale, method } = results;
  const percent = (x) => `${(100 * x).toFixed(1)}%`;
  const f1 = (id) => stale.methods.find((m) => m.id === id).f1.value.toFixed(2);

  await card(
    page,
    "Answer Recall",
    [
      "An agent answers questions about the Kubernetes docs and quotes its sources.",
      "A test harness checks that changes do not make it worse.",
      "When the docs move on, saved answers that may now be wrong are flagged.",
    ],
    6500,
  );

  if (meta.live.available) {
    await nav(page, "Ask");
    await caption(page, `1. Ask a question. ${meta.live.model} runs on this laptop.`);
    await sleep(2200);
    await click(page, page.getByLabel("Question"));
    await page.keyboard.type(QUESTION, { delay: 45 });
    await click(page, page.getByRole("button", { name: "Ask", exact: true }));
    await caption(page, "It searches the docs, then answers. Shown in real time.");
    await page.getByText(/How it got here/).waitFor({ timeout: 240_000 });
    await caption(page, "Every claim comes with the exact sentence it relied on, and a link to it.");
    await sleep(3500);
    await page.locator(".claim").nth(1).hover();
    await sleep(2000);
    await scrollTo(page, 100_000, 2600);
    await sleep(2000);
    await scrollTo(page, 0, 600);
  }

  await nav(page, "Recalls");
  await caption(page, "2. The docs change. Saved answers that may now be wrong are listed here.");
  await sleep(4000);
  const wanted = page.getByRole("table").getByRole("link", { name: /KubeletTracing/ });
  await click(page, (await wanted.count()) ? wanted.first() : page.getByRole("table").getByRole("link").first());
  await caption(page, "Old and new answer on the left, what changed in the docs on the right.");
  await sleep(5500);
  await click(page, page.getByRole("button", { name: "Before", exact: true }));
  await caption(page, "Switch between the text before, after, or with the changes marked.");
  await sleep(2200);
  await click(page, page.getByRole("button", { name: "After", exact: true }));
  await sleep(2200);
  await click(page, page.getByRole("button", { name: "Changes", exact: true }));
  await sleep(1500);
  const approve = page.getByRole("button", { name: "Approve correction" });
  await caption(page, "A person decides. The system only drafts the correction.");
  await sleep(1500);
  await click(page, approve);
  await page.getByText("Correction approved.").waitFor();
  await caption(page, "Approved. The earlier answer and what it quoted are kept.");
  await sleep(2000);
  await scrollTo(page, page.getByRole("heading", { name: "Earlier answer and what it quoted" }), 1600);
  await sleep(3500);
  await scrollTo(page, 0, 700);

  await nav(page, "Results");
  await caption(
    page,
    `3. Is the test harness any good? The agent was broken on purpose ${harness.total} ways: ` +
      `${harness.caught} were caught.`,
  );
  await sleep(4500);
  await scrollTo(page, page.getByRole("group", { name: "Choose a breakage" }), 1600);
  const missed = harness.mutants.find((m) => !m.caught);
  if (missed) {
    const strip = page.getByRole("group", { name: "Choose a breakage" });
    await click(page, strip.getByRole("button", { name: new RegExp(missed.id) }));
    await caption(page, `Choose a breakage to find it. ${missed.id} was missed.`);
    await sleep(4500);
  }
  const h2 = (name) => page.getByRole("heading", { level: 2, name });
  await scrollTo(page, h2("Deliberate breakages"), 1400);
  await caption(
    page,
    `Unchanged agent wrongly blocked: ${percent(harness.false_alarms.rate)} of comparisons. ` +
      "The target was 5%.",
  );
  await sleep(4500);
  await click(page, page.getByRole("button", { name: "First run, which failed" }));
  await caption(
    page,
    `The first run failed: it wrongly blocked the unchanged agent ` +
      `${percent(harness.first.false_alarms.rate)} of the time, so its catches meant nothing.`,
  );
  await sleep(6500);
  await click(page, page.getByRole("button", { name: "Second run", exact: true }));
  await caption(page, "One change to the agent later, it was run again. Not a blind test.");
  await sleep(3500);
  await scrollTo(page, h2("How the agent does"), 2000);
  await caption(
    page,
    `Unseen questions: ${percent(heldout.agent_correct.value)} right with search, ` +
      `${percent(heldout.no_search.value)} without.`,
  );
  await sleep(5000);
  await scrollTo(page, h2("What happens when the docs change"), 2000);
  await caption(
    page,
    `Finding outdated answers, F1 score: ${f1("ours")} here, ${f1("B2_section_changed")} by flagging ` +
      `edited sections, ${f1("B3_ask_again")} by asking again.`,
  );
  await sleep(5500);
  const bars = page.getByRole("group", { name: "Compare methods by" });
  await click(page, bars.getByRole("button", { name: "Model calls" }));
  const calls = (id) => stale.methods.find((m) => m.id === id).model_calls_per_1000;
  const times = (calls("B3_ask_again") / calls("ours")).toFixed(0);
  await caption(page, `Asking again costs about ${times === "3" ? "three" : times} times the model calls.`);
  await sleep(4500);

  await page.goto(`${BASE}/runs/compare?a=baseline&b=M03`);
  await page.getByText(/Blocked: overall fell/).waitFor();
  await caption(page, "4. One breakage up close: the agent answers without searching. Blocked.");
  await sleep(5500);
  const failed = page.locator('main a[href*="/cases/"]').first();
  await scrollTo(page, failed, 1600);
  await click(page, failed);
  await page.getByRole("button", { name: "Show the baseline beside it" }).waitFor();
  await caption(page, "Each failed question opens to the answer the agent gave and the result of every check.");
  await sleep(3500);
  await click(page, page.getByRole("button", { name: "Show the baseline beside it" }));
  await caption(page, "Side by side with the unchanged agent.");
  await sleep(1500);
  await scrollTo(page, 420, 2000);
  await sleep(4500);
  await scrollTo(page, 0, 600);

  await nav(page, "Review");
  await caption(
    page,
    `5. Still to do: a person's review. ${method.reviewed} of ${method.total} test items checked so far.`,
    { top: true },
  );
  await sleep(6500);

  await card(
    page,
    "What to keep in mind",
    [
      `The gate still raises false alarms above its target (${percent(harness.false_alarms.rate)}).`,
      "The second harness test was not blind: the agent was changed after the first.",
      method.reviewed === 0
        ? "No test label has been checked by a person yet."
        : `${method.reviewed} of ${method.total} test items have been checked by a person.`,
      "Open models and free compute only.",
    ],
    8000,
    { keep: true },
  );
}

// --- recording -----------------------------------------------------------------------------------

/** A frame is only sent when the page changes, so each lasts until the next, the last until the end. */
function encode(frames, endedAt) {
  const lines = ["ffconcat version 1.0"];
  frames.forEach((frame, i) => {
    const seconds = ((frames[i + 1]?.at ?? endedAt) - frame.at) / 1000;
    lines.push(`file ${frame.file}`, `duration ${Math.max(seconds, 0.001).toFixed(3)}`);
  });
  lines.push(`file ${frames.at(-1).file}`);
  writeFileSync(join(work, "frames.txt"), lines.join("\n"));
  mkdirSync(dirname(OUT), { recursive: true });
  execFileSync("ffmpeg", [
    ...["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", join(work, "frames.txt")],
    ...["-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "24"],
    ...["-movflags", "+faststart", OUT],
  ]);
}

const server = startApp();
let browser;
try {
  const meta = await waitForApp(server);
  const results = await api("/api/results");
  if (!meta.live.available) console.warn(`skipping the live question: ${meta.live.reason}`);

  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: SIZE, colorScheme: "light" });
  await page.addInitScript(pointer);
  const problems = [];
  page.on("pageerror", (error) => problems.push(error.message));
  await page.goto(BASE);
  await page.getByRole("heading", { level: 2 }).first().waitFor();

  const frames = [];
  await page.screencast.start({
    size: SIZE,
    quality: 92,
    onFrame: ({ data }) => {
      const file = join(work, `${String(frames.length).padStart(6, "0")}.jpg`);
      writeFileSync(file, data);
      frames.push({ file, at: Date.now() });
    },
  });
  await tour(page, meta, results);
  const endedAt = Date.now();
  await page.screencast.stop();

  if (problems.length) throw new Error(`the page reported errors: ${problems.join("; ")}`);
  encode(frames, endedAt);
  console.log(`wrote ${OUT}`);
} finally {
  await browser?.close();
  server.kill();
  rmSync(work, { recursive: true, force: true });
}
