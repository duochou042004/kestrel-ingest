import cloudflare from "@astrojs/cloudflare";
import { defineConfig, passthroughImageService } from "astro/config";

export default defineConfig({
  // Khong dung session va toi uu anh, tat di de khoi tao KV va Images thua tren Cloudflare
  session: false,
  image: { service: passthroughImageService() },
  // Thanh cong cu cua Astro che mat dong chu cuoi khung chat khi chay local
  devToolbar: { enabled: false },
  adapter: cloudflare({ imageService: "passthrough" }),
});
