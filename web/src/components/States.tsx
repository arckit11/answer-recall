import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { DEMO } from "../lib/api";

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="muted">
      Loading {what}…
    </p>
  );
}

export function Failure({ what, error }: { what: string; error: Error }) {
  return (
    <div role="alert" className="panel">
      <p className="font-semibold text-strike">Could not load {what}.</p>
      <p>{error.message}</p>
      <p className="small muted">
        {DEMO
          ? "This demo has no saved file for that page. Go back and choose another."
          : "Check that the server is running (`recall serve`), then reload the page."}
      </p>
    </div>
  );
}

export function NotMeasured({ reason }: { reason?: string | null }) {
  return (
    <p className="panel">
      <span className="font-semibold">Not measured yet.</span> {reason}
    </p>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="panel muted">{children}</p>;
}

export function Load<T>({
  query,
  what,
  children,
}: {
  query: UseQueryResult<T>;
  what: string;
  children: (data: T) => ReactNode;
}) {
  if (query.isPending) return <Loading what={what} />;
  if (query.isError) return <Failure what={what} error={query.error} />;
  return <>{children(query.data)}</>;
}
