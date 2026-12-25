"""Job chay moi ngay: scrape lai toan bo, chi upload phan thay doi roi thoat.

Chay: python main.py, hoac docker run -e API_KEY=... main.py
Exit khac 0 khi co loi, de noi dat lich bao lan chay do that bai.
"""

import logging
import sys

import requests

from kestrel import scraper, uploader

log = logging.getLogger("main")


def main():
    uploader.setup_logging()
    # Tao client truoc: thieu key thi dung ngay, khong scrape uong cong
    client = uploader.make_client()
    try:
        documents = scraper.build_documents(scraper.fetch_articles())
    except (requests.RequestException, RuntimeError) as error:
        # Khong sync voi danh sach thieu, vi sync se xoa cac bai vang mat khoi store
        log.error("Scrape that bai, giu nguyen store: %s", error)
        return 1
    log.info("Da scrape %d bai", len(documents))
    scraper.save(documents)
    counts = uploader.sync(client, documents)
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
