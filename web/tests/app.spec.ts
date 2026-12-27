// Runs against throwaway data served by tests/e2e_server.py, never the real reports or cases.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const SHOTS = "test-results/screens";

async function problems(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  return violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`);
}

const SCREENS: [string, string, string][] = [
  ["results", "/", "How this was measured"],
  ["ask", "/ask", "Ask the docs"],
  ["runs", "/runs", "Runs"],
  ["run", "/runs/fixture-broken", "Checks by family"],
  ["compare", "/runs/compare?a=fixture-baseline&b=fixture-broken", "Cases that now always fail"],
  ["case", "/runs/fixture-broken/cases/mini-01", "Trace"],
  ["recalls", "/recalls", "Why it was checked"],
  ["recall", "/recalls/1", "Docs then"],
  ["review", "/review", "Your name"],
];

for (const theme of ["light", "dark"] as const) {
  for (const [name, path, ready] of SCREENS) {
    test(`${name} is accessible and fits, ${theme}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
      for (const width of theme === "light" ? [1440, 768, 360] : [1440]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(path);
        await expect(page.getByRole("main").getByText(ready).first()).toBeVisible();
        await page.waitForLoadState("networkidle");
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
        expect(overflow, `sideways scroll at ${width}px`).toBe(0);
        await page.screenshot({ path: `${SHOTS}/${name}-${theme}-${width}.png`, fullPage: true });
      }
      expect(await problems(page)).toEqual([]);
    });
  }
}

test("ask a question and see the evidence beside the claim", async ({ page }) => {
  await page.goto("/ask");
  await page.getByLabel("Question").fill("How much data can a ConfigMap store, can it exceed 1 MiB?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByRole("group", { name: "Evidence for claim 1" })).toContainText("1 MiB");
  await expect(page.getByText("How it got here: 1 search")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/ask-answered.png`, fullPage: true });
});

test("compare two runs and open a failure", async ({ page }) => {
  await page.goto("/runs");
  await page.getByLabel("Include scripted runs that used no real model").check();
  await page.getByRole("button", { name: "Compare runs" }).click();
  await expect(page.getByText(/Blocked: overall fell/)).toBeVisible();
  for (const tick of await page.locator(".recharts-cartesian-axis-tick-value").allTextContents())
    expect(tick).not.toMatch(/\.\d\d/);
  await page.getByRole("link", { name: /^mini-/ }).first().click();
  await expect(page.getByText("First failing step").first()).toBeVisible();
  await page.getByRole("button", { name: "Show the baseline beside it" }).click();
  await expect(page.getByRole("region", { name: /^Baseline/ }).first()).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/case-side-by-side.png`, fullPage: true });
});

test("approve a recall and the earlier answer stays", async ({ page }) => {
  await page.goto("/recalls");
  await page.getByRole("table").getByRole("link").first().click();
  await page.getByRole("button", { name: "Approve correction" }).click();
  await expect(page.getByText("Correction approved.")).toBeVisible();
  await expect(page.getByText("Earlier answer and what it quoted")).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve correction" })).toHaveCount(0);
});

test("review a case with the keyboard", async ({ page }) => {
  await page.goto("/review");
  await expect(page.getByText(/^0 of \d+ decided/)).toBeVisible();
  // Without a name nothing is saved.
  await page.getByRole("button", { name: "Accept (A)" }).click();
  await expect(page.getByRole("alert")).toContainText("Enter your name first");
  await page.getByLabel("Your name").fill("Browser test");
  await page.getByRole("heading", { name: "Review" }).click();
  await page.keyboard.press("a");
  await expect(page.getByText(/^1 of \d+ decided/)).toBeVisible();
  await page.getByRole("button", { name: "Judge verdicts" }).click();
  await expect(page.getByText("The judge said")).toHaveCount(0);
  await page.getByRole("button", { name: "Yes" }).click();
  await expect(page.getByText("The judge said yes")).toBeVisible();
});

test("the menu opens on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 700 });
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Recalls" })).toBeHidden();
  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("link", { name: "Recalls" }).click();
  await expect(page.getByRole("heading", { name: "Recalls" })).toBeVisible();
});

test("a long run description does not push a narrow screen sideways", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 700 });
  await page.goto("/runs");
  await page.getByRole("checkbox", { name: /scripted runs/ }).check();
  await page.locator("main select").first().waitFor();
  await page.evaluate(() => {
    for (const option of document.querySelectorAll("main option"))
      option.textContent = "a change described at length ".repeat(8);
  });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
});

test("a rerun self-test says it is not blind and owns up to false alarms", async ({ page }) => {
  await page.route("**/api/results", async (route) => {
    const body = await (await route.fetch()).json();
    const run = {
      mutants: [{ id: "M01", what: "Stand-in breakage", caught: true, other_rules_verdict: "block" }],
      controls: [{ id: "N1", what: "Stand-in harmless change", verdict: "pass", other_rules_verdict: "pass" }],
      false_alarms: { rate: 0.2, blocked: 2, pairs: 10, note: "Stand-in." },
      caught: 1,
      run: 1,
      total: 1,
    };
    await route.fulfill({ json: { ...body, harness: { ...run, first: run } } });
  });
  await page.goto("/");
  await expect(page.getByText("it is not a blind test")).toBeVisible();
  await expect(page.getByText(/False alarms are above the .* the plan aimed for/)).toBeVisible();
});

// Stand-in figures, shaped like the API's, so the controls have something to move.
const interval = (value: number) => ({ value, low: value - 0.1, high: value + 0.1 });
const breakage = (id: string, caught: boolean, drop: number) => ({
  id,
  what: `Stand-in breakage ${id}`,
  caught,
  drop: interval(drop),
  other_rules_verdict: "block",
});
const selfTest = (caught: number, rate: number) => ({
  mutants: [breakage("M01", true, 0.5), breakage("M02", caught === 2, 0.2)],
  controls: [{ id: "N1", what: "Stand-in harmless change", verdict: "pass", other_rules_verdict: "pass" }],
  false_alarms: { rate, blocked: rate * 10, pairs: 10, note: "Stand-in." },
  caught,
  run: 2,
  total: 2,
});
const method = (id: string, f1: number, calls: number) => ({
  id,
  label: `Stand-in ${id}`,
  f1: interval(f1),
  precision: interval(f1),
  recall: interval(f1),
  model_calls_per_1000: calls,
});

test("choose a breakage, switch self-test runs and change what the bars show", async ({ page }) => {
  await page.route("**/api/results", async (route) => {
    const body = await (await route.fetch()).json();
    const harness = { ...selfTest(1, 0.2), first: selfTest(2, 0.9) };
    const stale = { methods: [method("ours", 0.8, 1000), method("other", 0.5, 3000)] };
    await route.fulfill({ json: { ...body, harness, stale } });
  });
  await page.goto("/");

  const rows = page.getByRole("region", { name: "Breakages table" }).locator("tbody tr");
  await page.getByRole("group", { name: "Choose a breakage" }).getByRole("button", { name: /M02/ }).click();
  await expect(page.locator("#row-M02")).toHaveClass("chosen");
  await page.getByRole("button", { name: /^Drop in pass rate/ }).click();
  await expect(rows.first()).toContainText("M02");

  await page.getByRole("button", { name: "First run, which failed" }).click();
  await expect(page.getByText("Unchanged agent blocked in 90.0%")).toBeVisible();
  await expect(page.getByText("it is not a blind test")).toBeHidden();

  const bars = page.getByRole("group", { name: "Compare methods by" });
  await bars.getByRole("button", { name: "Model calls" }).click();
  await expect(page.getByText("3,000 per 1,000")).toBeVisible();
  expect(await problems(page)).toEqual([]);
});

test("search and sort the runs", async ({ page }) => {
  await page.goto("/runs");
  await page.getByRole("checkbox", { name: /scripted runs/ }).check();
  const rows = page.getByRole("region", { name: "Runs table" }).locator("tbody tr");
  await expect(rows.first()).toBeVisible();
  await page.getByRole("searchbox", { name: "Find a run" }).fill("fixture-broken");
  await expect(rows).toHaveCount(1);
  await page.getByRole("searchbox", { name: "Find a run" }).fill("no such run");
  await expect(page.getByText("No run matches.")).toBeVisible();
});

test("read a recall before and after, and open every step of a case", async ({ page }) => {
  // The fixture's old and new answers are the same, so give this one a change to show.
  await page.route("**/api/recalls/1", async (route) => {
    const body = await (await route.fetch()).json();
    const answer = [
      { op: "same", text: "The limit is " },
      { op: "del", text: "1 MiB" },
      { op: "ins", text: "2 MiB" },
    ];
    await route.fulfill({ json: { ...body, answer } });
  });
  await page.goto("/recalls/1");
  const answer = page.getByRole("region", { name: "Answer then → now" });
  await expect(answer.locator("del, ins")).toHaveCount(2);
  await page.getByRole("button", { name: "After", exact: true }).click();
  await expect(answer.locator("del, ins")).toHaveCount(0);
  await expect(answer).toContainText("The limit is 2 MiB");

  await page.goto("/runs/fixture-broken/cases/mini-01");
  await page.getByRole("button", { name: "Expand all steps" }).click();
  const steps = page.locator("main ol details");
  await expect(steps.first()).toHaveAttribute("open", "");
  await expect(steps.last()).toHaveAttribute("open", "");
});
