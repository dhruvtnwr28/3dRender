import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { Gallery } from "./components/Gallery";

// The viewer pulls in Three.js + Spark (with its inline WASM decoder, ~1.2 MB
// gzipped), so it's loaded only when a scene is opened. The gallery stays light.
const ViewerPage = lazy(() => import("./components/ViewerPage").then((m) => ({ default: m.ViewerPage })));

export function App() {
  // BASE_URL lets the site live under a sub-path (e.g. GitHub Pages /splatscape/).
  return (
    <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, "")}>
      <Routes>
        <Route path="/" element={<Gallery />} />
        <Route
          path="/view"
          element={
            <Suspense fallback={<div className="loader" role="status">Loading viewer…</div>}>
              <ViewerPage />
            </Suspense>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
