import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router";

import { DEMO, get, type Meta } from "../lib/api";
import { day } from "../lib/format";

const LINKS = [
  ["/", "Results"],
  ["/ask", "Ask"],
  ["/runs", "Runs"],
  ["/recalls", "Recalls"],
  ...(DEMO ? [] : [["/review", "Review"]]),
];

type Theme = "light" | "dark";

function firstTheme(): Theme {
  const saved = localStorage.getItem("theme");
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export const useMeta = () => useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/api/meta") });

export function Layout({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(firstTheme);
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const meta = useMeta();
  const latest = meta.data?.snapshots.at(-1);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  useEffect(() => setOpen(false), [pathname]);

  const choose = () => {
    const next = theme === "dark" ? "light" : "dark";
    localStorage.setItem("theme", next);
    setTheme(next);
  };

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:p-2" onClick={skip}>
        Skip to content
      </a>
      <header className="sticky top-0 z-30 border-b border-line bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <Link to="/" className="font-serif text-[17px] font-semibold text-ink no-underline">
            Answer Recall
          </Link>
          <button
            type="button"
            className="button ml-auto min-[720px]:hidden"
            aria-expanded={open}
            aria-controls="nav"
            onClick={() => setOpen(!open)}
          >
            Menu
          </button>
          <nav
            id="nav"
            aria-label="Main"
            className={`${open ? "flex" : "hidden"} w-full flex-col gap-2 min-[720px]:flex min-[720px]:w-auto min-[720px]:flex-row min-[720px]:gap-5`}
          >
            {LINKS.map(([to, name]) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                className={({ isActive }) =>
                  `py-1 no-underline ${isActive ? "border-b-2 border-accent font-semibold text-ink" : "text-muted"}`
                }
              >
                {name}
              </NavLink>
            ))}
          </nav>
          <div
            className={`${open ? "flex" : "hidden"} w-full items-center gap-4 min-[720px]:ml-auto min-[720px]:flex min-[720px]:w-auto`}
          >
            {latest && <span className="small muted">Newest docs: {day(latest.as_of)}</span>}
            <button type="button" className="button small" onClick={choose}>
              {theme === "dark" ? "Light theme" : "Dark theme"}
            </button>
          </div>
        </div>
        {DEMO && (
          <p className="small muted mx-auto max-w-6xl px-4 pb-2">
            Public demo: saved results only. Asking, approving and reviewing run in the local app.
          </p>
        )}
      </header>
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        {children}
      </main>
      <footer className="border-t border-line">
        <p className="small muted mx-auto max-w-6xl px-4 py-4">
          Documentation text from kubernetes.io by The Kubernetes Authors, used under{" "}
          <a href="https://github.com/kubernetes/website/blob/main/LICENSE">CC BY 4.0</a>, with
          shortcodes rendered as plain text. This project is not affiliated with Kubernetes or the
          CNCF.
        </p>
      </footer>
    </div>
  );
}

// Under hash routing a "#main" link would change the page, so move focus instead.
function skip(event: { preventDefault: () => void }) {
  event.preventDefault();
  document.getElementById("main")?.focus();
}
