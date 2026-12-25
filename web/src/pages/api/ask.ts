import type { APIRoute } from "astro";
import { env, exports } from "cloudflare:workers";
import systemPrompt from "../../../../system_prompt.txt?raw";
import { ask, findStore } from "../../lib/gemini.ts";
import { PER_MINUTE, type Verdict } from "../../lib/limit.ts";

export const prerender = false;

const MAX_LENGTH = 500;
const BLOCKED: Record<Exclude<Verdict, "ok">, string> = {
  minute: `That is ${PER_MINUTE} questions in a minute. Wait a minute, then ask again.`,
  day: "This demo has used up its questions for today. Try again tomorrow.",
};

// Giu lai giua cac request tren cung isolate, bot mot lan goi mang
let store: string | undefined;

const reply = (body: unknown, status = 200) =>
  Response.json(body, { status, headers: { "cache-control": "no-store" } });

export const POST: APIRoute = async ({ request }) => {
  // Chi nhan JSON: trang khac khong gui duoc JSON sang day neu khong qua kiem tra CORS
  if (!request.headers.get("content-type")?.startsWith("application/json")) {
    return reply({ error: "Send the question as JSON." }, 415);
  }
  const body = (await request.json().catch(() => null)) as { question?: unknown } | null;
  const question = typeof body?.question === "string" ? body.question.trim() : "";
  if (!question || question.length > MAX_LENGTH) {
    return reply({ error: `Ask a question of 1 to ${MAX_LENGTH} characters.` }, 400);
  }

  const ip = request.headers.get("cf-connecting-ip") ?? "local";
  const verdict = await exports.Limiter.getByName("web").take(ip);
  if (verdict !== "ok") return reply({ error: BLOCKED[verdict] }, 429);

  try {
    store ??= await findStore(env.API_KEY);
    return reply(await ask(env.API_KEY, store, systemPrompt.trim(), question));
  } catch (error) {
    // Store co the da duoc tao lai, lan sau tim lai tu dau
    store = undefined;
    // Chi tiet loi cua Gemini de trong log, khong dua ra trinh duyet
    console.error("ask failed", error);
    return reply(
      { error: "Gemini is busy or out of free quota. Try again in a minute." },
      503,
    );
  }
};
