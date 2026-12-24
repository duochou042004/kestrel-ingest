"""Tai bai viet tu Zendesk Help Center va luu thanh Markdown sach.

Chay: python scraper.py
Ket qua: data/articles/<slug>.md va data/state.json
"""

import hashlib
import html
import json
import logging
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests
from bs4 import BeautifulSoup, NavigableString
from markdownify import MarkdownConverter
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API_URL = "https://support.optisigns.com/api/v2/help_center/en-us/articles.json"
MIN_ARTICLES = 30
DATA_DIR = Path(__file__).parent / "data"

HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]
# The la nam ngoai danh sach nay thuc ra la placeholder quen escape, vd "<your name>"
KNOWN_TAGS = set(HEADINGS) | set(
    "a article b blockquote br code col colgroup div em figcaption figure font hr i "
    "iframe img li ol p pre s section span strong sub sup table tbody td tfoot th "
    "thead tr u ul video source".split()
)

log = logging.getLogger("scraper")


# --- Tai du lieu -------------------------------------------------------------


def fetch_articles():
    """Tra ve moi bai cong khai. Bao loi neu thieu bai, de khong luu ket qua do dang."""
    session = requests.Session()
    # Retry mac dinh ton trong header Retry-After khi Zendesk tra 429
    retry = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    session.mount("https://", HTTPAdapter(max_retries=retry))

    # Sap theo ngay tao: bai vua duoc sua khong nhay trang giua luc dang tai
    params = {"per_page": 100, "sort_by": "created_at", "sort_order": "asc"}
    url, articles, expected = API_URL, {}, 0
    while url:
        response = session.get(url, params=params, timeout=30)
        response.raise_for_status()
        page = response.json()
        articles.update((a["id"], a) for a in page["articles"] if not a["draft"])
        expected = page["count"]
        # next_page da kem san query string
        url, params = page["next_page"], None

    if len(articles) != expected or len(articles) < MIN_ARTICLES:
        raise RuntimeError(f"Chi tai duoc {len(articles)}/{expected} bai")
    return list(articles.values())


# --- HTML -> Markdown --------------------------------------------------------


class ArticleConverter(MarkdownConverter):
    """Sua cac cho markdownify mac dinh lam mat hoac lam hong noi dung."""

    def escape(self, text, parent_tags):
        text = super().escape(text, parent_tags)
        # Dau _ giua tu ("grant_type") khong phai cu phap, escape chi lam ban chu
        text = re.sub(r"(?<!\w)_|_(?!\w)", r"\\_", text)
        # "<your tenant>" ngoai code se bi hieu la the HTML va bien mat khi render
        return re.sub(r"<(?=[\w/!?])", r"\\<", text)

    def convert_img(self, el, text, parent_tags):
        # Mac dinh bo URL anh khi anh nam trong heading hoac o bang
        alt = re.sub(r"[\s\[\]]+", " ", el.get("alt") or "").strip()
        return f"![{alt}]({_safe_url(el['src'])})" if el.get("src") else ""

    def convert_a(self, el, text, parent_tags):
        label = re.sub(r"\s+", " ", text)
        if not label.strip() or not el.get("href"):
            return text
        # Day khoang trang ra ngoai link, neu khong chu se dinh vao nhau
        before = " " if label[0] == " " else ""
        after = " " if label[-1] == " " else ""
        return f"{before}[{label.strip()}]({_safe_url(el['href'])}){after}"

    def convert_td(self, el, text, parent_tags):
        # Ky tu | trong o se lam vo cot cua bang
        return super().convert_td(el, re.sub(r"(?<!\\)\|", r"\\|", text), parent_tags)

    convert_th = convert_td


def to_markdown(article):
    """Chuyen mot bai tu API thanh noi dung file .md hoan chinh."""
    soup = BeautifulSoup(article["body"] or "", "html.parser")
    _restore_placeholders(soup)
    _clean_code_blocks(soup)
    _replace_embeds(soup)
    _convert_callouts(soup)
    _clean_headings(soup)
    _clean_inline(soup)
    _fix_links(soup, article["title"])

    body = ArticleConverter(
        heading_style="ATX",
        bullets="-",
        autolinks=False,
        escape_underscores=False,
        table_infer_header=True,
    ).convert_soup(soup)
    body = _remove_promo(_tidy(body))
    # Bot can dong "Article URL:" de trich dan dung dinh dang trong system prompt
    return f"# {article['title'].strip()}\n\nArticle URL: {article['html_url']}\n\n{body}\n"


def _safe_url(url):
    """Khoang trang va ngoac tron trong URL se cat dut cu phap link Markdown."""
    return url.strip().replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def _restore_placeholders(soup):
    for tag in soup.find_all(lambda t: t.name not in KNOWN_TAGS):
        tag.insert_before(f"<{' '.join([tag.name, *tag.attrs])}>")
        tag.unwrap()


def _clean_code_blocks(soup):
    for pre in soup.find_all("pre"):
        for br in pre.find_all("br"):
            br.replace_with("\n")
        # Bo span to mau cu phap, chi giu chu
        pre.string = pre.get_text().replace("\xa0", " ").strip("\n")


def _replace_embeds(soup):
    """Markdown khong co iframe/video, doi thanh link de khong mat noi dung."""
    for tag in soup.find_all(["iframe", "video"]):
        source = tag if tag.get("src") else tag.find("source", src=True)
        if source is None:
            tag.decompose()
            continue
        src = source["src"]
        link = soup.new_tag("a", href=f"https:{src}" if src.startswith("//") else src)
        link.string = (tag.get("title") or "").strip() or "Embedded video"
        paragraph = soup.new_tag("p")
        paragraph.append(link)
        tag.replace_with(paragraph)


def _convert_callouts(soup):
    """Bang mot cot chi la khung NOTE/TIP, khong phai du lieu dang bang."""
    for table in soup.find_all("table"):
        rows = [row.find_all(["td", "th"], recursive=False) for row in table.find_all("tr")]
        if any(len(cells) > 1 for cells in rows):
            continue
        quote = soup.new_tag("blockquote")
        for cells in rows:
            for cell in cells:
                block = soup.new_tag("div")
                block.extend(list(cell.contents))
                quote.append(block)
        table.replace_with(quote)


def _clean_headings(soup):
    for heading in soup.find_all(HEADINGS):
        if not heading.get_text(strip=True):
            # Heading rong bi bo, heading chi boc anh thi tra ve anh thuong
            heading.name = "p"
            continue
        for tag in heading.find_all(["strong", "b", "br"]):
            tag.replace_with(" ") if tag.name == "br" else tag.unwrap()
    # H1 danh rieng cho tieu de bai, nen ha ca bai mot cap de giu thu bac
    if soup.find("h1"):
        for heading in soup.find_all(HEADINGS):
            heading.name = f"h{min(int(heading.name[1]) + 1, 6)}"


def _clean_inline(soup):
    for text in soup.find_all(string=re.compile("[\xa0\u200b\ufeff]")):
        text.replace_with(re.sub("[\u200b\ufeff]", "", text.replace("\xa0", " ")))
    for rule in soup.find_all("hr"):
        rule.decompose()
    for tag in soup.find_all(["strong", "b", "em", "i"]):
        # Chu dam long nhau, hoac chi boc dau cau, deu lam hong cu phap **
        if tag.find_parent(tag.name) or not (re.search(r"\w", tag.get_text()) or tag.img):
            tag.unwrap()
    # <strong>a</strong><strong>b</strong> se thanh "**a****b**" neu khong gop lai
    soup.smooth()
    for tag in soup.find_all(["strong", "b", "em", "i"]):
        while tag.next_sibling is not None and tag.next_sibling.name == tag.name:
            tag.extend(list(tag.next_sibling.extract().contents))


def _heading_slugs(soup, title):
    """Gan moi heading voi anchor ma GitHub sinh ra, ke ca hau to -1, -2 khi trung."""
    slugs, seen = {}, {}
    for heading in [title, *soup.find_all(HEADINGS)]:
        text = heading if heading is title else heading.get_text()
        slug = re.sub(r"[^\w\- ]", "", " ".join(text.split()).lower()).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        slugs[id(heading)] = f"{slug}-{count}" if count else slug
    return slugs


def _fix_links(soup, title):
    """Markdown khong giu <a name>, nen tro link muc luc ve anchor cua heading."""
    slugs = _heading_slugs(soup, title)
    targets = {}
    for tag in soup.find_all(lambda t: t.get("name") or t.get("id")):
        if tag.name in HEADINGS:
            heading = tag
        else:
            heading = (
                tag.find_parent(HEADINGS)
                or tag.find_next(HEADINGS)
                or tag.find_previous(HEADINGS)
            )
        if heading is not None:
            for anchor in (tag.get("name"), tag.get("id")):
                targets.setdefault(anchor, slugs[id(heading)])

    for link in soup.find_all("a", href=True):
        href = link["href"].strip()
        if href.startswith("#"):
            # Vai link goc bi escape hai lan: "&amp;amp;"
            slug = targets.get(href[1:]) or targets.get(html.unescape(unquote(href[1:])))
            link["href"] = f"#{slug}" if slug else href
        elif re.fullmatch(r"[^\s/:@]+@[^\s/:@]+", href):
            link["href"] = f"mailto:{href}"


def _tidy(markdown):
    """Don dong trong va khoang trang thua, khong dung vao ben trong code block."""
    lines, in_code = [], False
    for line in markdown.strip().split("\n"):
        is_fence = line.lstrip("> ").startswith("```")
        if is_fence:
            in_code = not in_code
        if not in_code and not is_fence:
            if not line.strip("> \t"):
                line = line.strip()
                # Gop nhieu dong trong lien tiep, ke ca dong ">" trong blockquote
                if lines and lines[-1] == line:
                    continue
        lines.append(line)
    return "\n".join(lines)


def _remove_promo(markdown):
    """Bo cau quang cao lap lai o cuoi hang tram bai, van giu thong tin lien he ho tro."""
    markdown = re.sub(
        r"OptiSigns is (?:the|a) leader in \[?digital signage software(?:\]\([^)]*\))?\.\s*",
        "",
        markdown,
    )
    return re.sub(r"^#{2,6} That.s all\W*\n+", "", markdown, flags=re.MULTILINE).strip()


# --- Luu file va state -------------------------------------------------------


def article_slug(article):
    """Lay slug tu URL cong khai: .../articles/123-How-To -> how-to."""
    name = unquote(urlsplit(article["html_url"]).path.rsplit("/", 1)[-1])
    slug = re.sub(r"[^\w-]+", "-", re.sub(r"^\d+-?", "", name).lower()).strip("-")
    return slug or str(article["id"])


def build_documents(articles):
    """Tra ve {id: {id, slug, updated_at, content_hash, markdown}}."""
    documents, used = {}, set()
    for article in articles:
        slug = article_slug(article)
        if slug in used:
            slug = f"{slug}-{article['id']}"
        used.add(slug)
        markdown = to_markdown(article)
        documents[str(article["id"])] = {
            "id": article["id"],
            "slug": slug,
            "updated_at": article["updated_at"],
            # Hash noi dung thay vi tin updated_at: Zendesk doi updated_at ca khi
            # chi sua metadata, luc do khong can upload lai
            "content_hash": hashlib.sha256(markdown.encode()).hexdigest(),
            "markdown": markdown,
        }
    return documents


def save(documents, data_dir=DATA_DIR):
    """Ghi cac file .md, xoa file cua bai da go hoac doi ten, cuoi cung moi ghi state."""
    articles_dir = data_dir / "articles"
    articles_dir.mkdir(parents=True, exist_ok=True)
    for doc in documents.values():
        (articles_dir / f"{doc['slug']}.md").write_text(doc["markdown"], encoding="utf-8")

    current = {f"{doc['slug']}.md" for doc in documents.values()}
    for path in articles_dir.glob("*.md"):
        if path.name not in current:
            path.unlink()

    state = {
        key: {k: v for k, v in doc.items() if k != "markdown"} for key, doc in documents.items()
    }
    # Ghi qua file tam de state khong bao gio bi cut neu job chet giua chung
    temp = data_dir / "state.json.tmp"
    temp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, data_dir / "state.json")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        documents = build_documents(fetch_articles())
    except (requests.RequestException, RuntimeError) as error:
        log.error("Scrape that bai, giu nguyen du lieu cu: %s", error)
        return 1
    save(documents)
    log.info("Da luu %d bai vao %s", len(documents), DATA_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
