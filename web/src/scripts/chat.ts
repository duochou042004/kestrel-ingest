import DOMPurify from "dompurify";
import { marked } from "marked";
import type { Answer } from "../lib/gemini.ts";
import { splitAnswer, type Source } from "../lib/sources.ts";

const form = document.querySelector<HTMLFormElement>("#ask")!;
const input = document.querySelector<HTMLTextAreaElement>("#question")!;
const send = form.querySelector("button")!;
const transcript = document.querySelector<HTMLElement>("#transcript")!;
const titles = JSON.parse(document.querySelector("#titles")!.textContent!) as Record<string, string>;

let pending: AbortController | undefined;
let answers = 0;

DOMPurify.addHook("afterSanitizeAttributes", (node) => {
  if (node.tagName === "A") {
    node.setAttribute("target", "_blank");
    node.setAttribute("rel", "noopener");
  }
});

function add<K extends keyof HTMLElementTagNameMap>(parent: Element, tag: K, className = "", text = "") {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = text;
  parent.appendChild(element);
  return element;
}

function addLink(parent: Element, url: string, text: string) {
  const link = add(parent, "a", "", text);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
}

function refresh() {
  send.disabled = Boolean(pending) || !input.value.trim();
}

// Tren dien thoai, focus vao o nhap se bat ban phim che mat cau tra loi
function focusInput() {
  if (matchMedia("(pointer: fine)").matches) input.focus({ preventScroll: true });
}

function addDetails(reply: Element, sources: Source[]) {
  const details = add(reply, "div", "details");
  if (sources.length === 1) {
    const line = add(details, "p", "", "For more details: ");
    addLink(line, sources[0].url, sources[0].title);
    return;
  }
  add(details, "p", "", "For more details:");
  const list = add(details, "ul");
  for (const { url, title } of sources) addLink(add(list, "li"), url, title);
}

/** Hang cuoi: nut hien nguyen cac dong "Article URL:" (neu co nguon) va gio. */
function addFooter(reply: Element, sources: Source[]) {
  const footer = add(reply, "div", "footer");
  if (sources.length) {
    const toggle = add(footer, "button", "", "Show sources");
    const lines = add(reply, "div", "sources");
    toggle.type = "button";
    lines.id = `sources-${++answers}`;
    lines.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", lines.id);
    for (const { url } of sources) addLink(add(lines, "p", "", "Article URL: "), url, url);
    toggle.addEventListener("click", () => {
      lines.hidden = !lines.hidden;
      toggle.textContent = lines.hidden ? "Show sources" : "Hide sources";
      toggle.setAttribute("aria-expanded", String(!lines.hidden));
      if (!lines.hidden) lines.scrollIntoView({ block: "nearest" });
    });
  }
  add(footer, "time", "", new Date().toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }));
}

async function submit(question: string) {
  const request = new AbortController();
  pending = request;
  document.body.classList.add("asked");
  input.value = "";
  refresh();
  focusInput();

  const entry = add(transcript, "article", "entry");
  add(entry, "h2", "question", question);
  const reply = add(entry, "div", "reply");
  const avatar = add(reply, "img");
  avatar.src = "/favicon.svg";
  avatar.alt = "";
  const waiting = add(reply, "p", "waiting", "Searching the help articles. This can take up to a minute.");
  scrollTo(0, document.documentElement.scrollHeight);

  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question }),
      signal: request.signal,
    });
    const data = (await response.json()) as Answer & { error?: string };
    if (!response.ok) throw new Error(data.error);

    const { body, sources } = splitAnswer(data.text, titles);
    const html = await marked.parse(body, { breaks: true });
    if (request.signal.aborted) return;
    waiting.remove();
    add(reply, "div", "answer").innerHTML = DOMPurify.sanitize(html);
    if (sources.length) addDetails(reply, sources);
    addFooter(reply, sources);
  } catch (error) {
    // Bam "New chat" khi dang cho: hoi thoai da xoa, khong con gi de bao loi
    if (request.signal.aborted) return;
    waiting.remove();
    // fetch hoac JSON hong thi khong co loi nhan cho nguoi dung
    const known = error instanceof Error && error.name === "Error" && error.message;
    add(reply, "p", "error", known || "The server did not respond. Check your connection, then ask again.");
    if (!input.value) input.value = question;
  } finally {
    if (pending === request) {
      pending = undefined;
      refresh();
      // Cau tra loi dai hon man hinh thi cho doc tu dau, khong nhay xuong cuoi
      entry.scrollIntoView({ block: "start" });
    }
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (question && !pending) submit(question);
});

input.addEventListener("input", refresh);
input.addEventListener("keydown", (event) => {
  // isComposing: Enter dang chot chu cua bo go (tieng Viet, tieng Nhat...), chua phai gui
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  form.requestSubmit();
});

document.querySelector("#new-chat")!.addEventListener("click", () => {
  pending?.abort();
  pending = undefined;
  transcript.replaceChildren();
  document.body.classList.remove("asked");
  input.value = "";
  refresh();
  focusInput();
});

for (const example of document.querySelectorAll<HTMLButtonElement>("#examples button")) {
  example.addEventListener("click", () => submit(example.textContent!));
}

// Trinh duyet co the giu lai chu da go khi tai lai trang
refresh();
