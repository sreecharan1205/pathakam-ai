// main.jsx - starts the React app inside <div id="root"> in index.html.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
// Telugu fonts by Telugu type designers, bundled with the site (no requests to Google):
// Ponnala - the hand-cut title and scheme names; Mandali - all reading text;
// Noto Sans Telugu - only a fallback for the few symbols the other two do not have (like ₹).
import "@fontsource/ponnala/400.css";
import "@fontsource/mandali/400.css";
import "@fontsource/noto-sans-telugu/400.css";
import "./styles.css";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
