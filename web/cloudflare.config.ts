import { bindings, defineConfig } from "cf/config";

export default defineConfig({
  worker: {
    name: "kestrel-ingest",
    compatibilityDate: "2026-12-17",
    env: {
      API_KEY: bindings.secret(),
      // Moi IP 5 cau/phut, de mot nguoi khong dung het luot free tier cua Gemini
      ASK_LIMIT: bindings.rateLimit({ namespace: "1001", simple: { limit: 5, period: 60 } }),
    },
  },
});
