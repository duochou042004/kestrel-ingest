import assert from "node:assert/strict";
import { test } from "node:test";
import { PER_DAY, PER_MINUTE, take, type Usage } from "../src/lib/limit.ts";

const NOON = Date.parse("2026-12-25T12:00:00Z");

function run(steps: [ip: string, now: number][], start?: Usage) {
  let usage = start;
  const verdicts = steps.map(([ip, now]) => {
    const result = take(usage, ip, now);
    usage = result.usage;
    return result.verdict;
  });
  return { usage: usage!, verdicts };
}

test("moi IP toi da 5 cau trong mot phut, IP khac khong bi anh huong", () => {
  const burst = Array<[string, number]>(PER_MINUTE + 1).fill(["a", NOON]);
  const { verdicts, usage } = run([...burst, ["b", NOON], ["a", NOON + 59_999], ["a", NOON + 60_000]]);
  assert.deepEqual(verdicts, [...Array(PER_MINUTE).fill("ok"), "minute", "ok", "minute", "ok"]);
  assert.equal(usage.total, PER_MINUTE + 2, "cau bi chan khong tinh vao tong ngay");
  assert.deepEqual(Object.keys(usage.recent), ["a"], "IP het han thi bi xoa");
});

test("het tran trong ngay thi chan moi IP, sang ngay moi cua Google thi mo lai", () => {
  const start = { day: "2026-12-25", total: PER_DAY - 1, recent: {} };
  // 08:00 UTC la 0 gio o California, tuc 15:00 o Viet Nam
  const reset = Date.parse("2026-12-26T08:00:00Z");
  const { verdicts } = run([["a", NOON], ["b", NOON], ["c", reset - 1], ["c", reset]], start);
  assert.deepEqual(verdicts, ["ok", "day", "day", "ok"]);
});
