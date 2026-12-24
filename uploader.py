"""Dong bo cac bai Markdown len Gemini File Search store qua API.

Chay: python uploader.py (can API_KEY trong .env, va da chay scraper.py truoc)
"""

import io
import json
import logging
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from dotenv import load_dotenv
from google import genai
from google.genai import types

from scraper import DATA_DIR

STORE_NAME = "optibot-kb"
WORKERS = 5
UPLOAD_ATTEMPTS = 3
INDEX_TIMEOUT = 180

# Gemini dem "token" theo tu cach nhau boi khoang trang, toi da 512.
# 300 tu vua du mot muc huong dan; gop 50 tu de cac buoc khong bi cat roi nhau.
CHUNK_SIZE = 300
CHUNK_OVERLAP = 50
# Khoang cach giua hai dong "Article URL:" phai nho hon CHUNK_SIZE
URL_EVERY = 150

log = logging.getLogger("uploader")


def make_client():
    load_dotenv()
    api_key = os.getenv("API_KEY")
    if not api_key:
        raise SystemExit("Thieu API_KEY, xem .env.sample")
    # Free tier hay tra 429/503 tam thoi, nen de SDK tu thu lai
    retry = types.HttpRetryOptions(attempts=5, http_status_codes=[429, 500, 502, 503, 504])
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(retry_options=retry))


def find_store(client):
    return next(
        (s for s in client.file_search_stores.list() if s.display_name == STORE_NAME), None
    )


# --- Chunking ----------------------------------------------------------------


def prepare_text(markdown):
    """Lap lai dong "Article URL:" o tung muc cua bai.

    Bot chi thay cac chunk tim duoc. Neu URL chi nam o dau bai thi chunk giua bai
    khong co gi de trich dan.
    """
    url_line = next(li for li in markdown.split("\n") if li.startswith("Article URL:"))
    lines, words, in_code = [], 0, False
    for line in markdown.split("\n"):
        if line == url_line:
            words = 0
        # Khong chen vao giua code block
        elif not in_code and line.strip():
            is_heading = line.startswith("##")
            after_blank = bool(lines) and not lines[-1].strip()
            if (is_heading and words) or (words >= URL_EVERY and after_blank):
                lines += [url_line, ""]
                words = 0
        if line.lstrip("> ").startswith("```"):
            in_code = not in_code
        lines.append(line)
        words += len(line.split())
    # Chunk cuoi co the chi la vai cau duoi, nen dong bai cung bang URL
    return "\n".join(lines).rstrip() + f"\n\n{url_line}\n"


def count_chunks(text):
    """API khong tra ve so chunk, nen tinh lai theo dung cua so truot cua Gemini."""
    words = len(text.split())
    if words <= CHUNK_SIZE:
        return 1
    return math.ceil((words - CHUNK_OVERLAP) / (CHUNK_SIZE - CHUNK_OVERLAP))


# --- Delta sync --------------------------------------------------------------


def plan_changes(documents, remote_docs):
    """So hash cua tung bai voi metadata tren store.

    Store la nguon su that thay vi state.json, vi container chay hang ngay khong
    giu lai o dia.
    """
    known, current, others = set(), set(), {}
    for remote in remote_docs:
        meta = {m.key: m.string_value for m in remote.custom_metadata or []}
        article_id = meta.get("article_id")
        indexed = remote.state != types.DocumentState.STATE_FAILED
        if indexed:
            known.add(article_id)
        expected = documents.get(article_id, {}).get("content_hash")
        if indexed and expected == meta.get("content_hash") and article_id not in current:
            current.add(article_id)
        else:
            # Ban cu, ban trung do lan chay truoc bi ngat, hoac bai da bi go
            others.setdefault(article_id, []).append(remote.name)

    pending = [key for key in documents if key not in current]
    return {
        "added": [key for key in pending if key not in known],
        "updated": [key for key in pending if key in known],
        "skipped": [key for key in documents if key in current],
        "removed": [key for key in others if key not in documents],
        "old_names": others,
    }


def sync(client, documents):
    """Chi upload phan thay doi. Tra ve so luong tung loai de ghi log."""
    store = find_store(client) or client.file_search_stores.create(
        config={"display_name": STORE_NAME}
    )
    plan = plan_changes(documents, client.file_search_stores.documents.list(parent=store.name))
    to_upload = plan["added"] + plan["updated"]
    log.info("Store %s: can upload %d bai", store.name, len(to_upload))

    texts = {key: prepare_text(documents[key]["markdown"]) for key in documents}
    failed = set()

    def upload(key):
        try:
            _upload(client, store.name, documents[key], texts[key])
        except Exception as error:  # mot bai loi khong duoc lam hong ca lan chay
            log.error("Upload loi %s: %s", documents[key]["slug"], error)
            failed.add(key)

    with ThreadPoolExecutor(WORKERS) as pool:
        for done, _ in enumerate(pool.map(upload, to_upload), start=1):
            if done % 50 == 0:
                log.info("Da xu ly %d/%d bai", done, len(to_upload))

    # Xoa ban cu sau khi ban moi da index xong, de bot luon co du lieu tra loi
    for key, names in plan["old_names"].items():
        if key not in failed:
            for name in names:
                client.file_search_stores.documents.delete(name=name, config={"force": True})

    uploaded = [key for key in to_upload if key not in failed]
    counts = {
        "added": len([key for key in plan["added"] if key not in failed]),
        "updated": len([key for key in plan["updated"] if key not in failed]),
        "skipped": len(plan["skipped"]),
        "removed": len(plan["removed"]),
        "failed": len(failed),
    }
    log.info(" ".join(f"{name}={value}" for name, value in counts.items()))
    log.info(
        "Embedded lan nay: %d files, %d chunks",
        len(uploaded),
        sum(count_chunks(texts[key]) for key in uploaded),
    )
    in_store = uploaded + plan["skipped"]
    log.info(
        "Tong trong store: %d files, %d chunks",
        len(in_store),
        sum(count_chunks(texts[key]) for key in in_store),
    )
    return counts


def _upload(client, store_name, document, text):
    config = {
        "display_name": document["slug"],
        "mime_type": "text/markdown",
        "custom_metadata": [
            {"key": "article_id", "string_value": str(document["id"])},
            {"key": "content_hash", "string_value": document["content_hash"]},
        ],
        "chunking_config": {
            "white_space_config": {
                "max_tokens_per_chunk": CHUNK_SIZE,
                "max_overlap_tokens": CHUNK_OVERLAP,
            }
        },
    }
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        try:
            operation = client.file_search_stores.upload_to_file_search_store(
                file=io.BytesIO(text.encode()), file_search_store_name=store_name, config=config
            )
            _wait(client, operation)
            return
        except Exception:
            # Buoc index co the loi tam thoi ma retry HTTP cua SDK khong bat duoc
            if attempt == UPLOAD_ATTEMPTS:
                raise
            time.sleep(5 * attempt)


def _wait(client, operation):
    deadline = time.monotonic() + INDEX_TIMEOUT
    while not operation.done:
        if time.monotonic() > deadline:
            raise RuntimeError("Qua thoi gian cho index")
        time.sleep(2)
        operation = client.operations.get(operation)
    if operation.error:
        raise RuntimeError(f"Index that bai: {operation.error}")


def load_documents(data_dir=DATA_DIR):
    """Doc lai ket qua scraper.py tu o dia."""
    state = json.loads((data_dir / "state.json").read_text(encoding="utf-8"))
    for doc in state.values():
        path = data_dir / "articles" / f"{doc['slug']}.md"
        doc["markdown"] = path.read_text(encoding="utf-8")
    return state


def setup_logging():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Thu vien HTTP ghi moi request mot dong, lam chim cac so lieu can xem
    for name in ("httpx", "httpx2", "google_genai"):
        logging.getLogger(name).setLevel(logging.WARNING)


def main():
    setup_logging()
    counts = sync(make_client(), load_documents())
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
