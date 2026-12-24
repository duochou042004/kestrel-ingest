import { handle } from "@astrojs/cloudflare/handler";
import { DurableObject } from "cloudflare:workers";
import { take, type Usage, type Verdict } from "./lib/limit.ts";

/** Ca web dung chung mot doi tuong, nen dem dung du request vao trung tam nao. */
export class Limiter extends DurableObject {
  take(ip: string): Verdict {
    // Doc va ghi dong bo, khong co await o giua, nen gui don cung khong lot
    const { usage, verdict } = take(this.ctx.storage.kv.get<Usage>("usage"), ip, Date.now());
    this.ctx.storage.kv.put("usage", usage);
    return verdict;
  }
}

export default { fetch: handle };
