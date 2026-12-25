// Khong goi mang: thay fetch bang ban gia
import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";
import { ask, findStore, GeminiError, MODELS } from "../src/lib/gemini.ts";

afterEach(() => mock.restoreAll());

const ok = {
  candidates: [
    {
      content: { parts: [{ text: "nghi", thought: true }, { text: "tra loi" }] },
      groundingMetadata: {
        groundingChunks: [
          { retrievedContext: { title: "bai-a" } },
          { retrievedContext: { title: "bai-a" } },
        ],
      },
    },
  ],
};

/** replies: {model: status loi}; model khong co trong do thi tra loi binh thuong. */
function fakeFetch(failures: Record<string, number>) {
  return mock.method(globalThis, "fetch", async (url: string) => {
    const model = url.match(/models\/(.+):/)![1];
    const status = failures[model];
    return status ? new Response("loi", { status }) : Response.json(ok);
  });
}

test("het luot hoac qua tai thi chuyen model, bo phan suy nghi, gop nguon trung", async () => {
  const fetched = fakeFetch({ [MODELS[0]]: 429, [MODELS[1]]: 503 });
  const answer = await ask("khoa", "stores/1", "prompt", "hi");
  assert.deepEqual(answer, { text: "tra loi", sources: ["bai-a"], model: MODELS[2] });

  const [url, init] = fetched.mock.calls[2].arguments as unknown as [string, RequestInit];
  assert.ok(!url.includes("khoa"), "key khong duoc nam trong URL");
  const body = JSON.parse(init.body as string);
  assert.equal(body.systemInstruction.parts[0].text, "prompt");
  assert.deepEqual(body.tools[0].fileSearch.fileSearchStoreNames, ["stores/1"]);
});

test("loi do minh goi sai thi dung ngay", async () => {
  const fetched = fakeFetch({ [MODELS[0]]: 400 });
  await assert.rejects(ask("k", "s", "p", "hi"), GeminiError);
  assert.equal(fetched.mock.callCount(), 1);
});

test("moi model deu qua tai thi thu them mot vong roi moi bao loi", async () => {
  const fetched = fakeFetch(Object.fromEntries(MODELS.map((model) => [model, 503])));
  await assert.rejects(ask("k", "s", "p", "hi"), { status: 503 });
  assert.equal(fetched.mock.callCount(), MODELS.length * 2);
});

test("tim store theo ten, khong co thi bao loi", async () => {
  const stores = [{ name: "stores/9", displayName: "optibot-kb" }];
  mock.method(globalThis, "fetch", async () => Response.json({ fileSearchStores: stores }));
  assert.equal(await findStore("k"), "stores/9");
  mock.restoreAll();
  mock.method(globalThis, "fetch", async () => Response.json({}));
  await assert.rejects(findStore("k"), { status: 404 });
});
