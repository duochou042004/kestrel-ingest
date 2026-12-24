import { bindings, defineConfig, exports } from "cf/config";
import * as entrypoint from "./src/worker.ts" with { type: "cf-worker" };

export default defineConfig({
  worker: {
    name: "kestrel-ingest",
    entrypoint,
    compatibilityDate: "2026-12-17",
    // Nguoi dung o Viet Nam bi dua vao trung tam Hong Kong, noi Gemini API khong phuc vu
    placement: { region: "gcp:us-east4" },
    env: {
      API_KEY: bindings.secret(),
    },
    // Khong dung bindings.rateLimit: no chi dem gan dung, thu that thi khong chan duoc
    exports: { Limiter: exports.durableObject({ storage: "sqlite" }) },
  },
});
