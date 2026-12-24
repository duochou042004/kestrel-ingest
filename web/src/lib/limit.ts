// Luat dem luot hoi. Tach khoi Durable Object de test duoc ma khong can workerd.

export const PER_MINUTE = 5;
// Tran chung cho ca web, chua lai luot free tier cua Gemini cho ask.py
export const PER_DAY = 50;
const MINUTE_MS = 60_000;

export interface Usage {
  day: string;
  total: number;
  recent: Record<string, number[]>;
}

export type Verdict = "ok" | "minute" | "day";

// Google tinh ngay theo gio Thai Binh Duong khi cap lai luot
const pacificDay = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Los_Angeles" });

export function take(before: Usage | undefined, ip: string, now: number): { usage: Usage; verdict: Verdict } {
  const day = pacificDay.format(now);
  const usage: Usage = { day, total: before?.day === day ? before.total : 0, recent: {} };
  // Bo cac lan hoi qua mot phut, nen khong giu IP lau hon can thiet
  for (const [key, times] of Object.entries(before?.recent ?? {})) {
    const kept = times.filter((time) => now - time < MINUTE_MS);
    if (kept.length) usage.recent[key] = kept;
  }
  const mine = usage.recent[ip] ?? [];
  if (mine.length >= PER_MINUTE) return { usage, verdict: "minute" };
  if (usage.total >= PER_DAY) return { usage, verdict: "day" };
  usage.recent[ip] = [...mine, now];
  usage.total += 1;
  return { usage, verdict: "ok" };
}
