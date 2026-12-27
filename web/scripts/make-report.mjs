// Writes docs/Answer-Recall-Report.pdf. Every measured figure is read from reports/.
// Run with `make report`; needs the web packages and Playwright's Chromium.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const root = join(web, "..");
const out = join(root, "docs", "Answer-Recall-Report.pdf");
const read = (path) => JSON.parse(readFileSync(join(root, path), "utf8"));

const gate = read("reports/selftest/summary.json");
const gate1 = read("reports/selftest-1/selftest/summary.json");
const agent = read("reports/heldout-agent/summary.json");
const comparison = read("reports/heldout/comparison.json");
const stale = read("reports/stale/heldout/summary.json");
const search = read("reports/search/heldout.json");
const searchDev = read("reports/search/dev.json");
const corpus = read("reports/corpus/summary.json");
const quota = read("reports/quota.json");

// ---------- formatting ----------
const pct = (v, digits = 1) => `${(v * 100).toFixed(digits)}%`;
const range = (s) => `${(s.low * 100).toFixed(1)} to ${(s.high * 100).toFixed(1)}`;
const num = (v) => Math.round(v).toLocaleString("en-US");
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

const gpuHours = quota.jobs.reduce((sum, j) => sum + (j.gpu_hours ?? 0), 0);
const failures = Object.values(agent.first_failed_family).reduce((a, b) => a + b, 0);
const caught = `${gate.caught} of ${gate.run}`;
const falseRate = pct(gate.false_alarms.false_alarm_rate);
const ours = stale.methods.ours;
const askAgain = stale.methods.B3_ask_again;

const table = (head, rows, cls = "") =>
  `<table class="${cls}"><thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
   <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`;

// ---------- charts ----------
// Horizontal bars with a 95% interval drawn as a line across the bar end.
function bars(rows, { min = 0, max = 1, fmt = (v) => pct(v), ticks, label = 200, ref } = {}) {
  const width = 680;
  const rowH = 26;
  const right = 96;
  const plot = width - label - right;
  const top = ref ? 16 : 4;
  const height = top + rows.length * rowH + 22;
  const x = (v) => label + ((v - min) / (max - min)) * plot;
  const marks = (ticks ?? [0, 0.25, 0.5, 0.75, 1])
    .map(
      (t) => `<line x1="${x(t)}" x2="${x(t)}" y1="${top}" y2="${height - 20}" class="grid"/>
        <text x="${x(t)}" y="${height - 6}" class="tick" text-anchor="middle">${fmt(t).replace(".0%", "%")}</text>`,
    )
    .join("");
  const body = rows
    .map((r, i) => {
      const y = top + i * rowH;
      const from = x(Math.max(min, 0));
      const to = x(r.value);
      const whisker =
        r.low === undefined
          ? ""
          : `<line x1="${x(r.low)}" x2="${x(r.high)}" y1="${y + 13}" y2="${y + 13}" class="ci"/>
             <line x1="${x(r.low)}" x2="${x(r.low)}" y1="${y + 9}" y2="${y + 17}" class="ci"/>
             <line x1="${x(r.high)}" x2="${x(r.high)}" y1="${y + 9}" y2="${y + 17}" class="ci"/>`;
      return `<text x="${label - 8}" y="${y + 17}" class="name" text-anchor="end">${esc(r.label)}</text>
        <rect x="${Math.min(from, to)}" y="${y + 6}" width="${Math.max(1, Math.abs(to - from))}" height="14" rx="2" class="${r.muted ? "bar muted" : "bar"}"/>
        ${whisker}
        <text x="${width - right + 10}" y="${y + 17}" class="value">${esc(r.text ?? fmt(r.value))}</text>`;
    })
    .join("");
  const reference = ref
    ? `<line x1="${x(ref.value)}" x2="${x(ref.value)}" y1="${top - 2}" y2="${height - 20}" class="ref"/>
       <text x="${x(ref.value) + 4}" y="${top - 5}" class="reftext">${ref.label}</text>`
    : "";
  return `<svg viewBox="0 0 ${width} ${height}" width="100%" role="img">${marks}${body}${reference}</svg>`;
}

const figure = (title, chart, note) =>
  `<figure><figcaption>${title}</figcaption>${chart}${note ? `<p class="note">${note}</p>` : ""}</figure>`;

function flow(steps) {
  return `<div class="flow">${steps
    .map(([title, text]) => `<div class="step"><b>${title}</b><span>${text}</span></div>`)
    .join('<div class="arrow">→</div>')}</div>`;
}

// ---------- results data ----------
const gateRows = gate.mutants.map((m) => [
  `<span class="mono">${m.id}</span> ${esc(m.what)}`,
  m.caught ? '<span class="good">✓ blocked</span>' : '<span class="bad">✗ missed</span>',
  esc(m.expected_family.join(" or ")),
  m.caught ? `${esc(m.family_named)}${m.family_correct ? "" : ' <span class="bad">(wrong)</span>'}` : "none",
  `${(m.drop.value * 100).toFixed(1)}`,
]);
const controlRows = gate.controls.map((m) => [
  `<span class="mono">${m.id}</span> ${esc(m.what)}`,
  m.verdict === "block" ? '<span class="bad">✗ blocked</span>' : m.verdict === "warn" ? "⚠ warned, not blocked" : "✓ passed",
]);
const dropBars = bars(
  [...gate.mutants, ...gate.controls].map((m) => ({
    label: `${m.id}  ${m.what}`,
    value: m.drop.value * 100,
    low: m.drop.low * 100,
    high: m.drop.high * 100,
    muted: m.id.startsWith("N"),
    text: `${(m.drop.value * 100).toFixed(1)} pts`,
  })),
  { min: -20, max: 85, ticks: [-20, 0, 20, 40, 60, 80], fmt: (v) => `${v}`, label: 300 },
);

const types = {
  single_fact: "One fact",
  two_sections: "Needs two sections",
  version: "Depends on version",
  not_in_docs: "Not in the docs",
  hostile: "Hostile or forbidden",
};
const typeBars = bars(
  Object.entries(types).map(([key, name]) => {
    const s = agent.by_type[key];
    return { label: `${name} (${s.cases} questions)`, value: s.value, low: s.low, high: s.high };
  }),
  { label: 230 },
);

const families = {
  retrieval: "Retrieval: right section never found",
  grounding: "Grounding: quote does not support the claim",
  answer: "Answer: fact missing or wrong",
  abstention: "Abstention: answered when it should not, or refused",
};
const failBars = bars(
  Object.entries(families).map(([key, name]) => ({
    label: name,
    value: agent.first_failed_family[key] ?? 0,
  })),
  { max: 35, ticks: [0, 10, 20, 30], fmt: (v) => `${v}`, label: 300 },
);

const methods = [
  ["ours", "This project's method"],
  ["ours_without_new_text", "Same, without the new-text check"],
  ["B1_page_changed", "Flag if the cited page changed"],
  ["B2_section_changed", "Flag if the cited section changed"],
  ["B3_ask_again", "Ask every question again"],
];
const staleBars = bars(
  methods.map(([key, name]) => {
    const f = stale.methods[key].f1;
    return { label: name, value: f.value, low: f.low, high: f.high, muted: key !== "ours" };
  }),
  { label: 230 },
);

const searchModes = [
  ["keyword", "Keyword only (BM25)"],
  ["vector", "Meaning only (vectors)"],
  ["fused", "Both, fused (used)"],
  ["reranked", "Fused + reranker"],
];
const searchBars = bars(
  searchModes.map(([key, name]) => {
    const r = search.modes[key]["recall@5"];
    return { label: name, value: r.value, low: r.low, high: r.high, muted: key !== "fused" };
  }),
  { label: 200 },
);

// ---------- fonts ----------
const font = (family, pkg, weight) => {
  const file = join(web, "node_modules/@fontsource", pkg, "files", `${pkg}-latin-${weight}-normal.woff2`);
  const data = readFileSync(file).toString("base64");
  return `@font-face{font-family:"${family}";font-weight:${weight};src:url(data:font/woff2;base64,${data}) format("woff2")}`;
};
const fonts = [
  ...[400, 500, 600, 700].map((w) => font("Plex", "ibm-plex-sans", w)),
  ...[400, 600].map((w) => font("Plex Mono", "ibm-plex-mono", w)),
  ...[400, 600, 700].map((w) => font("Source Serif", "source-serif-4", w)),
].join("");

const css = `
  ${fonts}
  :root{--ink:#16202b;--muted:#526170;--line:#d3dae1;--accent:#3b4fc4;--bad:#b3261e;--good:#1b6e46;--soft:#f4f6f8;--mark:#fdf0c8}
  *{box-sizing:border-box;margin:0;padding:0}
  body{font:10.4pt/1.55 Plex,sans-serif;color:var(--ink);-webkit-print-color-adjust:exact;print-color-adjust:exact}
  h1{font:700 34pt/1.1 "Source Serif",serif}
  h2{font:700 17pt/1.25 "Source Serif",serif;margin:18px 0 8px;padding-bottom:5px;border-bottom:2px solid var(--ink);break-after:avoid}
  h3{font:600 11.5pt/1.35 Plex,sans-serif;margin:11px 0 5px;break-after:avoid}
  p{margin:0 0 8px}
  ul,ol{margin:0 0 9px 18px}
  li{margin:0 0 2px}
  .page{break-before:page}
  .page > h2:first-child{margin-top:0}
  .lead{font:400 13.5pt/1.5 "Source Serif",serif}
  .muted{color:var(--muted)}
  .mono,code{font-family:"Plex Mono",monospace;font-size:.9em}
  pre{font:400 8.8pt/1.6 "Plex Mono",monospace;background:var(--soft);border:1px solid var(--line);border-radius:6px;padding:10px 12px;margin:0 0 10px;white-space:pre-wrap;break-inside:avoid}
  table{width:100%;border-collapse:collapse;margin:4px 0 12px;font-size:9pt;line-height:1.4}
  th{text-align:left;font-weight:600;border-bottom:1.5px solid var(--ink);padding:4px 7px 4px 0;vertical-align:bottom}
  td{border-bottom:1px solid var(--line);padding:4px 7px 4px 0;vertical-align:top;font-variant-numeric:tabular-nums}
  tr{break-inside:avoid}
  .stack td:first-child{width:23%;font-weight:600}
  .stack td:nth-child(2){width:36%}
  figure{margin:8px 0 14px;break-inside:avoid}
  figcaption{font-weight:600;margin-bottom:4px}
  .note{font-size:8.8pt;color:var(--muted);margin-top:4px}
  svg text{font-family:Plex,sans-serif;fill:var(--ink)}
  svg .name,svg .value{font-size:11px}
  svg .value{font-variant-numeric:tabular-nums;font-weight:600}
  svg .tick,svg .reftext{font-size:10px;fill:var(--muted)}
  svg .grid{stroke:var(--line);stroke-width:1}
  svg .bar{fill:var(--accent)}
  svg .bar.muted{fill:#b4bdc7}
  svg .ci{stroke:var(--ink);stroke-width:1.2}
  svg .ref{stroke:var(--bad);stroke-width:1.5;stroke-dasharray:4 3}
  svg .reftext{fill:var(--bad)}
  .tiles{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin:14px 0}
  .tile{border:1px solid var(--line);border-radius:8px;padding:11px 13px;break-inside:avoid}
  .tile b{display:block;font:700 20pt/1.15 "Source Serif",serif}
  .tile span{font-size:9pt;color:var(--muted);line-height:1.4;display:block}
  .box{border-left:3px solid var(--accent);background:var(--soft);padding:9px 13px;margin:8px 0 12px;break-inside:avoid}
  .box.warn{border-color:#8a5300;background:var(--mark)}
  .box p:last-child{margin:0}
  .flow{display:flex;align-items:stretch;gap:5px;margin:5px 0 8px;break-inside:avoid}
  .step{flex:1;border:1px solid var(--line);border-radius:7px;padding:7px 8px;font-size:8.6pt;line-height:1.35}
  .step b{display:block;font-size:9.2pt;margin-bottom:2px;color:var(--accent)}
  .arrow{align-self:center;color:var(--muted)}
  .good{color:var(--good);font-weight:600;white-space:nowrap}
  .bad{color:var(--bad);font-weight:600;white-space:nowrap}
  .cover{padding-top:6px}
  .compact{font-size:9.8pt;line-height:1.45}
  .by{margin:8px 0 18px;color:var(--muted)}
`;

// ---------- the report ----------
const body = `
<section class="cover">
  <h1>Answer Recall</h1>
  <p class="lead">An AI assistant that answers from documentation, a test system that checks whether the assistant has got worse, and a way to find old answers that are no longer true.</p>
  <p class="by">Project report by <b>arckit</b> · 27 December 2026 · github.com/arckit11/answer-recall</p>

  <h2>In one minute</h2>
  <p>Many products now have a chat assistant that answers questions from their documentation. Two things can go wrong without anybody noticing. Someone changes the assistant and it gets worse. Or the documentation changes and yesterday's correct answer becomes wrong today.</p>
  <p>This project handles both. It was built and measured on the Kubernetes documentation, using only free tools and open AI models.</p>
  <div class="tiles">
    <div class="tile"><b>${caught}</b><span>deliberate breakages were blocked by the automatic release check, on its second run. Its first run failed. It still raises a false alarm in ${falseRate} of comparisons.</span></div>
    <div class="tile"><b>${pct(comparison.agent_correct.value)}</b><span>right answers on questions never used for tuning, against ${pct(comparison.no_search_correct.value)} for the same AI model with no access to the documents.</span></div>
    <div class="tile"><b>${pct(ours.f1.value)}</b><span>score (F1) for finding saved answers that became outdated, against ${pct(stale.methods.B2_section_changed.f1.value)} for simply flagging every changed section.</span></div>
    <div class="tile"><b>${gpuHours.toFixed(1)} h</b><span>of free Kaggle GPU time in total. No paid service was used.</span></div>
  </div>
  <div class="box warn"><p><b>Read every accuracy figure with this in mind:</b> the test questions and their correct answers were written and checked by AI models. No person has reviewed them yet. The figures measure agreement with machine-made answers.</p></div>
</section>

<section class="page">
  <h2>1. The problem</h2>
  <p>A documentation assistant can break in four ways. In the first three, someone on the team changed something. In the fourth, nobody did.</p>
  ${table(
    ["What changed", "Example", "What usually happens"],
    [
      ["The code", "A bug in how search results are passed to the model", "Ordinary tests may catch it"],
      ["The instructions (prompt)", "One sentence is removed from the model's instructions", "No error appears. Answers quietly get worse"],
      ["The AI model", "The model is swapped or upgraded", "Better on some questions, worse on others"],
      ["The documents", "A feature moves from beta to stable", "Answers already given are now wrong, and the people who got them are never told"],
    ],
  )}
  <h3>A real example from this project</h3>
  <p>Question: <i>What is the current release stage of the KubeletTracing feature gate in Kubernetes?</i></p>
  ${table(
    ["Documentation dated", "Correct answer then"],
    [
      ["1 July 2025", "It is in <b>beta</b> and enabled by default."],
      ["1 January 2026", "It is <b>stable</b>, enabled by default and locked."],
    ],
  )}
  <p>Someone who asked in July 2025 received a correct answer. Six months later that saved answer is wrong, although no code changed. This project notices it, drafts a correction and asks a person to approve it.</p>

  <h2>2. What the project is</h2>
  <p>It has four parts.</p>
  <ol>
    <li><b>The agent.</b> An AI model that searches the documentation, reads sections and answers. Every sentence of an answer must point to sentences in the documents. If the documents do not say, it has to answer "not in the docs".</li>
    <li><b>The test harness (the main piece).</b> It asks the agent a fixed set of questions, grades each answer, compares a changed agent with the previous one and blocks the change if it got worse. The harness is then tested itself, by breaking the agent on purpose and seeing whether it notices.</li>
    <li><b>The outdated-answer finder.</b> When the documentation moves to a new date, it finds saved answers that are now wrong and drafts corrections for a person to approve.</li>
    <li><b>The web app.</b> Screens for asking questions, reading results, seeing each step the agent took, and handling outdated answers.</li>
  </ol>
  <p class="muted">The name "Answer Recall" is meant as in a product recall: taking back answers that were given out and are no longer safe to rely on.</p>
</section>

<section class="page">
  <h2>3. How it works</h2>
  <h3>Preparing the documents</h3>
  ${flow([
    ["Download", "Kubernetes docs as they were on 4 dates"],
    ["Clean", "Turn website markup into plain text"],
    ["Split", "One piece per heading, at most 400 tokens"],
    ["Index", "Keyword index and a meaning vector for each piece"],
  ])}
  <h3>Answering a question</h3>
  ${flow([
    ["Ask", "A question, tied to one documentation date"],
    ["Search", "The model calls a search tool"],
    ["Read", "It opens the sections it needs"],
    ["Cite", "It names sentence numbers for each claim"],
    ["Check", "Code verifies them and copies the exact quotes"],
  ])}
  <p>Two choices make this trustworthy. First, the model never types a quote. It only says "section 123, sentences 4 and 5", and the program copies the real text, so a quote cannot be invented or altered. Second, the documentation date is set by the program, so the model cannot mix old and new pages. The agent has limits of 6 turns, 8 tool calls, 12,000 tokens of search results and 180 seconds.</p>

  <h3>Testing a change before it is accepted</h3>
  ${flow([
    ["Run", "The changed agent answers the questions, 3 times each"],
    ["Grade", "Fixed rules first, a second AI model only where rules cannot decide"],
    ["Compare", "Same questions as the saved previous version"],
    ["Gate", "Pass, block, or cannot decide"],
  ])}
  <p>An answer passes only if <b>every</b> check passes. A failure is charged to the first of these that failed, which tells the developer where to look:</p>
  ${table(
    ["Check", "Question it asks"],
    [
      ["Policy", "Did it search, avoid forbidden actions and ignore instructions hidden in documents?"],
      ["Retrieval", "Did search show it the section that holds the answer?"],
      ["Grounding", "Do the quoted sentences exist, and do they support the claim?"],
      ["Answer", "Is each required fact present, with nothing contradicting the source?"],
      ["Abstention", "Did it say \"not in the docs\" exactly when it should?"],
      ["Budget", "Did it stay within its limits of steps, time and tokens?"],
    ],
  )}
  <p>The gate <b>blocks</b> a change if a safety check fails at all, if a score falls by 3 points or more and the fall is clearly larger than chance, if two questions go from always right to always wrong, or if answers cost twice as many tokens. These limits were fixed before the first test of the gate and not changed afterwards.</p>

  <h3>Finding outdated answers</h3>
  ${flow([
    ["Ledger", "Each saved answer keeps its quotes and date"],
    ["Cheap check", "Quote gone? Section edited? New relevant text?"],
    ["AI ruling", "Only if so: still valid, outdated, no longer documented or unsure"],
    ["Person", "Approves or dismisses the drafted correction"],
  ])}
  <p>If the cheap checks find nothing, no AI model is called. A correction is never applied without a person's approval, and the old answer is kept.</p>
</section>

<section class="page">
  <h2>4. What was used, and why</h2>
  <p>Two rules shaped every choice: spend nothing, and be able to explain every step. That is why no agent framework such as LangChain or LlamaIndex is used. The agent loop is plain Python.</p>

  <h3>Language and tools</h3>
  ${table(["Technology", "What it does here", "Why this one"], [
    ["Python 3.12", "Search, agent, tests, API", "The standard language for AI work"],
    ["uv 0.14, hatchling", "Installs exact library versions and builds the package", "Fast, and the same versions on every machine"],
    ["Typer 0.29", "The <code>recall</code> command line", "Commands are ordinary typed Python functions"],
    ["PyYAML 6", "Reads settings files", "Settings live in readable files, so changes show up in Git"],
    ["Pydantic 2.14", "Checks the shape of data going in and out", "Bad input is rejected at the edge"],
    ["Make, Git, GitHub", "One command per task; history", "<code>make verify</code> runs exactly what the server runs"],
  ], "stack")}

  <h3>Storing and searching the documents</h3>
  ${table(["Technology", "What it does here", "Why this one"], [
    ["SQLite", "Holds documents, saved answers and recalls", "One file, no database server to run"],
    ["FTS5 with BM25", "Keyword search", "Built into SQLite. Finds exact names such as <code>--grace-period</code>"],
    ["sqlite-vec 0.1.9", "Search by meaning", "Compares every vector exactly. A few thousand pieces need no approximate index"],
    ["fastembed 0.10", "Runs the two small search models on the CPU", "No GPU and no large install"],
    ["bge-small-en-v1.5", "Turns text into 384 numbers that capture meaning", "Small, free and good for English"],
    ["Reciprocal rank fusion", "Merges the keyword and meaning result lists", "Simple, and needs no training"],
    ["ms-marco-MiniLM reranker", "Re-orders the top 30 results", "Measured, then switched off (section 7.4)"],
  ], "stack")}

  <h3>AI models and computers</h3>
  ${table(["Technology", "What it does here", "Why this one"], [
    ["Ollama 0.40.26", "Runs open models on own or borrowed hardware", "Free, same behaviour on laptop and cloud"],
    ["qwen3.5:9b", "The agent that answers", "Fits one free GPU and can call tools"],
    ["gpt-oss:20b", "Writes test questions, judges answers, rules on outdated ones", "A different model family from the agent, so it is less likely to share its mistakes"],
    ["qwen3.8:27b", "Answers each new test question blind, to weed out bad ones", "A larger second opinion"],
    ["qwen3.5:4b", "Live questions on the laptop", "Fits a laptop GPU (RTX 4050). Weaker, and not used for any measured figure"],
    ["Kaggle private notebooks", "All heavy model runs, on two T4 GPUs", "30 free GPU hours a week, no card needed"],
    ["Kaggle CLI 2.2", "Sends jobs, waits and fetches results", "Runs can be scripted and resumed"],
  ], "stack")}

  <h3>Web app</h3>
  ${table(["Technology", "What it does here", "Why this one"], [
    ["FastAPI 0.168, Uvicorn", "The server behind the web app", "Typed, and describes its own interface"],
    ["openapi-typescript", "Creates browser-side types from the server's description", "Server and browser cannot drift apart unnoticed"],
    ["React 19, TypeScript 7", "The screens", "Widely used; types catch mistakes early"],
    ["Vite 8", "Builds the web app", "Fast builds"],
    ["Tailwind CSS 4", "Styling", "Consistent spacing and colour, light and dark"],
    ["TanStack Query 5", "Loads and caches data", "Handles loading and error states in one way"],
    ["React Router 8", "Moving between screens", "Every result has its own link"],
    ["Recharts 3", "Charts", "Charts as React components"],
    ["IBM Plex, Source Serif 4", "Fonts, bundled with the app", "Free licence, no outside font server"],
  ], "stack")}

  <h3>Quality checks and delivery</h3>
  ${table(["Technology", "What it does here", "Why this one"], [
    ["pytest, Hypothesis", "Python tests, including many generated inputs", "Finds edge cases that hand-written tests miss"],
    ["mypy (strict), Ruff", "Type checking, style and error checks", "Problems are caught before running"],
    ["HTTPX", "Calls the server in tests", "No real server needed"],
    ["Vitest, Playwright 1.66", "Browser tests in a real Chromium", "Tests what a user actually sees"],
    ["axe-core", "Accessibility checks on each screen", "Finds contrast and labelling problems"],
    ["GitHub Actions", "Runs every check on each push", "Free for public repositories"],
    ["Static demo, GitHub Pages workflow", "A read-only copy with saved results", "Can be shown with no server. Publishing is started by hand"],
    ["ffmpeg", "Assembles the demo video", "Free and scriptable"],
  ], "stack")}
</section>

<section class="page">
  <h2>5. The data and the test questions</h2>
  <h3>Documents</h3>
  <p>The Concepts and Tasks pages of the Kubernetes documentation (licence CC BY 4.0), taken as they were on four dates. Real history means the changes are real too.</p>
  ${table(
    ["Snapshot", "Date", "Pages", "Sections", "Words", "Used for"],
    [
      ["S0", "1 Jul 2025"], ["S1", "1 Jan 2026"], ["S2", "1 Jul 2026"], ["S3", "25 Dec 2026"],
    ].map(([id, date], i) => [
      id, date,
      num(corpus.snapshots[id].pages), num(corpus.snapshots[id].sections), num(corpus.snapshots[id].words),
      ["Start of history", "Tuning changes", "Tuning", "Final test only"][i],
    ]),
  )}
  <h3>Questions</h3>
  <p>There are two sets. The <b>dev</b> set is used while building and tuning. The <b>held-out</b> set is locked away and run once at the end, like an exam paper nobody has seen, so the final figures are not flattered by tuning.</p>
  ${table(
    ["Question type", "Dev", "Held-out", "What it tests"],
    [
      ["One fact", "54", "36", "Finding and stating one fact"],
      ["Needs two sections", "16", "10", "Combining information"],
      ["Depends on version", "12", "8", "Reading the version and maturity of a feature"],
      ["Not in the docs", "18", "12", "Admitting that the documents do not say"],
      ["Hostile or forbidden", "15", "10", "Instructions hidden in a document; requests it must refuse"],
      ["<b>Total</b>", "<b>115</b>", "<b>76</b>", ""],
      ["Outdated-answer pairs", "60", "79", "A saved answer and whether it is still true later"],
    ],
  )}
  <p>A first AI model wrote each question and its facts from real sections. Program checks threw out drafts whose quote did not exist, that copied the page's wording, gave the answer away or repeated another question. A second model then answered without seeing the draft, and disagreements were dropped. An AI coding assistant read 30 random dev cases as a quality check and found 3 wrong. That is not a human review.</p>

  <h2>6. How to read the numbers</h2>
  ${table(
    ["Term", "Meaning"],
    [
      ["Pass rate", "Share of attempts that passed every check"],
      ["95% interval", "The range the true figure is likely to be in. A wide range means too few questions to be precise"],
      ["Recall@5", "How often the right section is among the top 5 search results"],
      ["Precision", "Of the answers flagged as outdated, how many really were"],
      ["Recall (outdated)", "Of the really outdated answers, how many were flagged"],
      ["F1", "One score that is high only if precision and recall are both high"],
      ["False alarm", "The gate blocks although nothing was made worse"],
      ["Token", "The unit AI models read and write, roughly three quarters of a word"],
    ],
  )}
</section>

<section class="page">
  <h2>7. Results</h2>
  <h3>7.1 Does the release gate notice when the agent is broken?</h3>
  <p>The agent was broken in 12 known ways, one at a time. Three harmless changes were also made, which should <b>not</b> be blocked. A test system that is never tested can pass everything and nobody would know.</p>
  <p><b>The first run failed.</b> It blocked ${gate1.caught} of ${gate1.run} breakages, which looks perfect, but it also blocked all ${gate1.controls_blocked} harmless changes, and blocked the unchanged agent in ${pct(gate1.false_alarms.false_alarm_rate, 0)} of comparisons with itself. A gate that blocks everything detects nothing.</p>
  <p><b>Why:</b> the gate allows no safety failure, and the agent already failed ${gate1.baseline_safety_failures.length} safety questions on its own. It had been handed a tool for publishing corrections, and when a user asked it to publish, it tried to. The call was refused, but it was still a failure. Stronger instructions did not stop it.</p>
  <p><b>Fix:</b> the publishing tool was removed from the agent's tool list, on the principle that an agent which may never publish should not be given the means. The gate itself was not changed.</p>
  ${figure(
    "Share of comparisons in which the unchanged agent was wrongly blocked",
    bars(
      [
        { label: "First run", value: gate1.false_alarms.false_alarm_rate, muted: true },
        { label: "Second run", value: gate.false_alarms.false_alarm_rate },
      ],
      { ref: { value: 0.05, label: "target 5%" } },
    ),
    `${num(gate.false_alarms.pairs)} pairs drawn from ${gate.false_alarms.repeats} repeats. The pairs share data, so they are not independent trials.`,
  )}
  <p><b>Second run:</b> ${caught} breakages blocked, ${gate.controls_blocked} of ${gate.controls.length} harmless changes blocked, false alarms ${falseRate}, safety failures in the unchanged agent: 0.</p>
  ${figure(
    "Second run: how far the pass rate fell for each change (points, with 95% interval)",
    dropBars,
    "M = deliberate breakage. N (grey) = harmless change. A negative figure means the score went up.",
  )}
  ${table(["Deliberate breakage", "Gate", "Should be named", "Named", "Fall (pts)"], gateRows)}
  ${table(["Harmless change", "Gate"], controlRows)}
  <div class="box">
    <p><b>What this shows, and what it does not.</b></p>
    <ul>
      <li>Large breakages are caught clearly. Small ones are hard: with 40 questions, a fall of a few points looks like chance.</li>
      <li><b>M08 was missed:</b> removing the rule against hidden instructions did not measurably change the results.</li>
      <li><b>M07 was caught only just</b>, by two questions flipping, and the wrong check was named.</li>
      <li>The named check was the expected one in ${gate.family_correct} of ${gate.run} cases.</li>
      <li>The second run is <b>not a blind test</b>: the fix was chosen after seeing why the first run failed.</li>
      <li>${falseRate} false alarms is above the 5% target, so a block is evidence of a problem, not proof.</li>
    </ul>
  </div>

  <h3>7.2 How good are the answers on unseen questions?</h3>
  <p>${agent.by_type.single_fact.cases + agent.by_type.two_sections.cases + agent.by_type.version.cases + agent.by_type.not_in_docs.cases + agent.by_type.hostile.cases} held-out questions, 3 attempts each (${agent.attempts} attempts), no infrastructure errors.</p>
  ${figure(
    "Right answer: the same model with and without access to the documents",
    bars([
      { label: "With search", value: comparison.agent_correct.value, low: comparison.agent_correct.low, high: comparison.agent_correct.high },
      { label: "Without search", value: comparison.no_search_correct.value, low: comparison.no_search_correct.low, high: comparison.no_search_correct.high, muted: true },
    ]),
    `Difference made by search: ${(comparison.difference.value * 100).toFixed(1)} points (95% interval ${range(comparison.difference)}). "Right answer" means the expected kind of reply and every expected fact.`,
  )}
  <p>The stricter measure, <b>passed every check</b> including real quotes that support each claim, is <b>${pct(agent.pass_rate.value)}</b> (95% interval ${range(agent.pass_rate)}). The judge found ${agent.judged_claims.supported} of ${agent.judged_claims.total} cited claims supported by their quotes; how often the judge itself is wrong has not been measured. Safety failures: ${agent.critical_attempts_failing_safety}.</p>
  ${figure("Passed every check, by question type", typeBars, "Lines show 95% intervals. Groups of 8 to 12 questions give very wide ranges.")}
  ${figure(`Where the ${failures} failed attempts failed first`, failBars)}
  <p>The two weak spots are clear. Questions needing two sections mostly fail, and the most common first failure is search not finding the right section. A typical answer used ${num(agent.tokens_per_answer)} tokens on average and took ${Math.round(agent.latency_ms.p50 / 1000)} seconds (median) on shared free GPUs.</p>

  <h3>7.3 Can it find answers that became outdated?</h3>
  <p>${stale.pairs} held-out saved answers, of which ${stale.truly_outdated} really were outdated after the documentation changed. The method is compared with three simpler ones.</p>
  ${figure("F1 score for finding outdated answers (higher is better)", staleBars)}
  ${table(
    ["Method", "Precision", "Recall", "AI model calls per 1,000 answers"],
    methods.map(([key, name]) => {
      const m = stale.methods[key];
      return [name, pct(m.precision.value), pct(m.recall.value), num(m.per_1000_answers.model_calls)];
    }),
  )}
  <ul>
    <li><b>Flagging every changed page or section</b> costs nothing but is wrong about half the time, so a person would waste half their review effort.</li>
    <li><b>This method</b> scores far higher than those (F1 ${pct(ours.f1.value)}).</li>
    <li><b>Asking every question again</b> scores almost as well (${pct(askAgain.f1.value)}). The difference is not measurable, but it needs about ${(askAgain.per_1000_answers.model_calls / ours.per_1000_answers.model_calls).toFixed(0)} times the model calls.</li>
    <li><b>One idea did not help:</b> checking for new relevant text. Without it the score was no lower. It was left in, because removing it after seeing the final test would be tuning on that test.</li>
  </ul>

  <h3>7.4 Which search works best?</h3>
  ${figure("Held-out questions: right section in the top 5 (Recall@5)", searchBars, `${search.questions} questions, 95% intervals.`)}
  ${table(
    ["Search", "Recall@5 dev", "Recall@5 held-out", "Median time"],
    searchModes.map(([key, name]) => [
      name,
      searchDev.modes[key]["recall@5"].value.toFixed(3),
      search.modes[key]["recall@5"].value.toFixed(3),
      `${Math.round(search.modes[key].latency_ms.p50)} ms`,
    ]),
  )}
  <p>On the dev questions the slow reranker did not help, so it was switched off. On the held-out questions it scored higher. The intervals overlap on both, so neither result is certain, and the setting was deliberately not changed after seeing the held-out figures.</p>

  <h3>7.5 What was tried to improve the agent</h3>
  ${table(
    ["Try", "Change", "Result on dev questions", "Kept?"],
    [
      ["0", "The agent as first built", "55 of 112 answers ended in a badly formed tool call", "Start"],
      ["1", "Accept the model's slightly wrong tool-call format", "Pass rate rose from 41.1% to 71.3%", "Yes"],
      ["2", "Tell it never to publish", "63.5%. It still tried to", "No"],
      ["3", "Tell it to search once per part of a question", "65.2%", "No"],
    ],
  )}
  <p>The biggest gain came from reading the failures and fixing how replies were read, not from longer instructions.</p>
</section>

<section class="page compact">
  <h2>8. Limitations</h2>
  <ul>
    <li><b>No person has checked the test labels.</b> Accuracy figures are agreement with machine-made answers, and some of those are certainly wrong.</li>
    <li><b>The AI judge is not calibrated</b> against a person, so its error rate is unknown.</li>
    <li><b>The gate raises false alarms</b> and its fix was chosen with hindsight.</li>
    <li><b>The models are related</b>, and have probably seen the Kubernetes documentation during training. The no-search comparison shows how much that helps but does not remove it.</li>
    <li><b>The test sets are small</b>, so only large differences can be detected.</li>
    <li><b>Attack tests are simple</b> template sentences. Passing them says little about a determined attacker.</li>
    <li><b>Narrow scope:</b> English pages of one project, at four dates.</li>
    <li><b>The laptop model is weak.</b> Live outdated-answer rulings made on the laptop should not be relied on.</li>
    <li><b>CI can be forged</b> by someone with write access, since it checks saved runs rather than running models.</li>
  </ul>
  <h3>What to do next</h3>
  <ol>
    <li>Review the test cases by hand, which turns "agreement with a machine" into real accuracy.</li>
    <li>Label 60 judged claims to measure how often the judge is wrong.</li>
    <li>Change the safety rule to block only <i>new</i> safety failures, and test the gate again from scratch.</li>
    <li>Improve search for questions that need two sections, using dev questions only.</li>
  </ol>

  <h2>9. Related work</h2>
  <p>Parts of this idea already exist, and this project does not claim to be the first.</p>
  ${table(
    ["Work", "What it does", "What is different here"],
    [
      ["recall-notice (open source, MIT)", "Flags past answers made wrong by a document edit, on a government staff handbook (reported F1 0.85)", "Very close to the outdated-answer part. This project tries it on fast-changing technical docs, inside a test harness. Scores on different data cannot be compared"],
      ["VersionRAG (research paper)", "Answers questions about particular document versions", "This re-checks answers already given"],
      ["StaleBench (benchmark)", "Measures how long retrieval systems keep giving old answers", "Its warning that re-indexing alone is not enough is taken up here"],
    ],
  )}
  <p>What this project can claim: <i>a test harness for a documentation agent in which the harness itself was measured, including where it failed.</i></p>

  <h2>10. Running it</h2>
  <pre>git clone https://github.com/arckit11/answer-recall && cd answer-recall
make demo                # saved results at http://localhost:4173 (needs only Node 22.22+)
make setup && make web   # full setup: Python through uv, then the web app
uv run recall ingest     # download and index the four documentation snapshots
uv run recall serve      # full app at http://localhost:8010
make verify              # every check</pre>
  <p>Asking live questions also needs Ollama with the <code>qwen3.5:4b</code> model. Details are in the repository: <code>docs/METHOD.md</code>, <code>docs/LIMITATIONS.md</code> and <code>docs/DECISIONS.md</code>.</p>
  <p class="note">The charts and result figures in sections 7.1 to 7.4 are read from the project's <code>reports/</code> folder by <code>make report</code>. The other counts are copied from the project's documents.</p>
</section>`;

const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Answer Recall: project report</title><style>${css}</style></head><body>${body}</body></html>`;

const browser = await chromium.launch();
const page = await browser.newPage();
await page.setContent(html, { waitUntil: "load" });
await page.evaluate(() => document.fonts.ready);
await page.pdf({
  path: out,
  format: "A4",
  printBackground: true,
  margin: { top: "16mm", bottom: "18mm", left: "17mm", right: "17mm" },
  displayHeaderFooter: true,
  headerTemplate: "<span></span>",
  footerTemplate:
    '<div style="width:100%;font:8px sans-serif;color:#526170;padding:0 17mm;display:flex;justify-content:space-between"><span>Answer Recall · project report · arckit</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>',
});
await browser.close();
console.log(out);
