// Tach cac dong "Article URL:" ma de bat bot phai ghi, de giao dien hien ten bai thay cho URL dai.

export interface Source {
  url: string;
  title: string;
}

const LINE = /^[\s>*•-]*Article URL:[*_\s]*(.*)$/i;
const URLS = /https?:\/\/[^\s<>()[\]*,;]+/g;

/** Ma bai -> ten bai, lay tu noi dung cac file data/articles/*.md. */
export function titleTable(articles: string[]): Record<string, string> {
  const table: Record<string, string> = {};
  for (const article of articles) {
    const title = article.match(/^# (.+)/)?.[1].trim();
    const id = article.match(/^Article URL: \S+\/articles\/(\d+)/m)?.[1];
    if (title && id) table[id] = title;
  }
  return table;
}

function titleOf(url: string, titles: Record<string, string>): string {
  const [, id, slug] = url.match(/\/articles\/(\d+)-?([^/?#]*)/) ?? [];
  if (id && titles[id]) return titles[id];
  // Daily job khong commit data/, nen bai moi co the chua co trong bang
  try {
    return decodeURIComponent(slug ?? "").replaceAll("-", " ").trim() || url;
  } catch {
    return url;
  }
}

export function splitAnswer(text: string, titles: Record<string, string>) {
  const sources = new Map<string, Source>();
  const body = text.split("\n").filter((line) => {
    const rest = line.trim().match(LINE)?.[1];
    const urls = rest?.match(URLS);
    // Dong con chu khac ngoai URL thi giu lai, tranh lam mat noi dung
    if (!rest || !urls || /[^\s<>()[\]*_,;.]/.test(rest.replace(URLS, ""))) return true;
    for (const found of urls) {
      const url = found.replace(/[.\s]+$/, "");
      const key = url.match(/\/articles\/(\d+)/)?.[1] ?? url;
      if (!sources.has(key)) sources.set(key, { url, title: titleOf(url, titles) });
    }
    return false;
  });
  return { body: body.join("\n").trim(), sources: [...sources.values()] };
}
