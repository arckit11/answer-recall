import { Route, Routes } from "react-router";

import { Layout } from "./components/Layout";
import { DEMO } from "./lib/api";
import { Ask } from "./pages/Ask";
import { Case } from "./pages/Case";
import { Compare } from "./pages/Compare";
import { NotFound } from "./pages/NotFound";
import { Recall } from "./pages/Recall";
import { Recalls } from "./pages/Recalls";
import { Results } from "./pages/Results";
import { Review } from "./pages/Review";
import { Run } from "./pages/Run";
import { Runs } from "./pages/Runs";

export function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Results />} />
        <Route path="/ask" element={<Ask />} />
        <Route path="/runs" element={<Runs />} />
        <Route path="/runs/compare" element={<Compare />} />
        <Route path="/runs/:id" element={<Run />} />
        <Route path="/runs/:id/cases/:caseId" element={<Case />} />
        <Route path="/recalls" element={<Recalls />} />
        <Route path="/recalls/:id" element={<Recall />} />
        {!DEMO && <Route path="/review" element={<Review />} />}
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Layout>
  );
}
