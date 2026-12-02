// vite.config.js - settings for the React development server and the production build.
//
// While developing (npm run dev, http://localhost:5173), requests to the API paths below are
// passed on to the FastAPI server at http://localhost:8000, so both must be running.
// In production (npm run build), the files in dist/ are served by FastAPI itself, from the same
// address as the API, so no extra settings are needed.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const API = "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/ask": API,
      "/chunks": API,
      "/feedback": API,
      "/schemes": API,
      "/health": API,
    },
  },
});
