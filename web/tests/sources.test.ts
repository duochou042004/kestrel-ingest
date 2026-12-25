import assert from "node:assert/strict";
import { test } from "node:test";
import { splitAnswer, titleTable } from "../src/lib/sources.ts";

const BASE = "https://support.optisigns.com/hc/en-us/articles";
const titles = titleTable([
  `# How to Use YouTube with OptiSigns\n\nArticle URL: ${BASE}/360051014713-How-to-Use-YouTube-with-OptiSigns\n\nHi`,
  "khong co tieu de",
]);

test("bang ten bai tra theo ma so, bo file thieu tieu de", () => {
  assert.deepEqual(titles, { "360051014713": "How to Use YouTube with OptiSigns" });
});

test("khong co dong nguon thi giu nguyen cau tra loi", () => {
  assert.deepEqual(splitAnswer("I don't know.", titles), { body: "I don't know.", sources: [] });
});

test("tach dong nguon, ke ca khi co hai dau cach cuoi, gach dau dong hoac in dam", () => {
  const url = `${BASE}/360051014713-How-to-Use-YouTube-with-OptiSigns`;
  for (const line of [
    `Article URL: ${url}  `,
    `* Article URL: ${url}`,
    `**Article URL:** ${url}`,
    `Article URL: <${url}>`,
    `Article URL: [${url}](${url})`,
    `Article URL: ${url}\r`,
  ]) {
    assert.deepEqual(
      splitAnswer(`* Click **Save**.\n\n${line}`, titles),
      { body: "* Click **Save**.", sources: [{ url, title: "How to Use YouTube with OptiSigns" }] },
      line,
    );
  }
});

test("nhieu nguon: giu thu tu, bo trung, bai chua co trong bang lay ten tu URL", () => {
  const { sources } = splitAnswer(
    [
      `Article URL: ${BASE}/44669013147923-Kiosk32`,
      `Article URL: ${BASE}/360051014713`,
      `Article URL: ${BASE}/1-Set-Up-100%-Zoom`,
      `Article URL: ${BASE}/360051014713-How-to-Use-YouTube-with-OptiSigns`,
    ].join("\n"),
    titles,
  );
  assert.deepEqual(
    sources.map((source) => source.title),
    ["Kiosk32", "How to Use YouTube with OptiSigns", `${BASE}/1-Set-Up-100%-Zoom`],
  );
});

test("dong co chu khac ngoai URL thi khong bi xoa", () => {
  const text = `Article URL: ${BASE}/1-A covers the free plan only.`;
  assert.deepEqual(splitAnswer(text, titles), { body: text, sources: [] });
});
