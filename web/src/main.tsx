import "@fontsource-variable/atkinson-hyperlegible-next";
import "@fontsource-variable/big-shoulders-display";
import "./styles/global.css";
import "./styles/gallery.css";
import "./styles/viewer.css";
import "./animations/gsap"; // registers GSAP plugins + defaults before any component runs

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";

const root = document.getElementById("root");
if (!root) throw new Error("#root element missing from index.html");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
