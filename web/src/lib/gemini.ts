// Ban TypeScript cua ask.py. Goi REST thang vi goi free cua Workers chi cho 10 ms CPU,
// nap ca SDK la phi.

const API = "https://generativelanguage.googleapis.com/v1beta";
const STORE_NAME = "optibot-kb";
// Cung thu tu va thoi gian cho nhu ask.py
export const MODELS = ["gemini-4-hydrogen", "gemini-helium", "gemini-3.6-flash"];
const TIMEOUT_MS = 120_000;
// Qua tai (503) thuong het sau vai giay, nen thu them mot vong roi moi bao loi
const ROUNDS = 2;
const PAUSE_MS = 3_000;

export interface Answer {
  text: string;
  sources: string[];
  model: string;
}

export class GeminiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function call(path: string, apiKey: string, body?: unknown) {
  const response = await fetch(`${API}/${path}`, {
    method: body ? "POST" : "GET",
    // Key nam trong header, khong nam trong URL, de khong lot vao log
    headers: { "x-goog-api-key": apiKey, "content-type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) {
    const detail = (await response.text()).slice(0, 300);
    throw new GeminiError(response.status, detail);
  }
  return response.json() as Promise<any>;
}

export async function findStore(apiKey: string): Promise<string> {
  const { fileSearchStores = [] } = await call("fileSearchStores?pageSize=20", apiKey);
  const store = fileSearchStores.find((s: any) => s.displayName === STORE_NAME);
  if (!store) throw new GeminiError(404, `store ${STORE_NAME} not found`);
  return store.name;
}

export async function ask(
  apiKey: string,
  store: string,
  systemPrompt: string,
  question: string,
): Promise<Answer> {
  const body = {
    systemInstruction: { parts: [{ text: systemPrompt }] },
    contents: [{ role: "user", parts: [{ text: question }] }],
    tools: [{ fileSearch: { fileSearchStoreNames: [store] } }],
  };
  let lastError: unknown;
  for (const [index, model] of Array(ROUNDS).fill(MODELS).flat().entries()) {
    if (index > 0 && index % MODELS.length === 0) {
      await new Promise((resolve) => setTimeout(resolve, PAUSE_MS));
    }
    try {
      const data = await call(`models/${model}:generateContent`, apiKey, body);
      const candidate = data.candidates?.[0];
      const text = (candidate?.content?.parts ?? [])
        .filter((part: any) => part.text && !part.thought)
        .map((part: any) => part.text)
        .join("");
      const titles = (candidate?.groundingMetadata?.groundingChunks ?? [])
        .map((chunk: any) => chunk.retrievedContext?.title)
        .filter(Boolean);
      return { text: text || "(no answer)", sources: [...new Set<string>(titles)], model };
    } catch (error) {
      // 4xx khac 429 la do minh goi sai, doi model cung khong het
      const status = error instanceof GeminiError ? error.status : 0;
      if (status >= 400 && status < 500 && status !== 429) throw error;
      lastError = error;
    }
  }
  throw lastError;
}
