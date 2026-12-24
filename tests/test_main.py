"""Test ma thoat va thu tu cac buoc cua daily job, khong goi mang."""

import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).parent.parent))

import main

DOCUMENTS = {"1": {"id": 1}}


@pytest.fixture
def calls(monkeypatch):
    """Thay moi buoc cham toi mang hoac o dia bang ban ghi lai loi goi."""
    calls = []
    monkeypatch.setattr(main.uploader, "make_client", lambda: "client")
    monkeypatch.setattr(main.scraper, "fetch_articles", lambda: ["article"])
    monkeypatch.setattr(main.scraper, "build_documents", lambda articles: DOCUMENTS)
    monkeypatch.setattr(main.scraper, "save", lambda documents: calls.append(("save", documents)))
    return calls


@pytest.mark.parametrize("failed, exit_code", [(0, 0), (2, 1)])
def test_exit_code_follows_failed_uploads(monkeypatch, calls, failed, exit_code):
    def sync(client, documents):
        calls.append(("sync", documents))
        return {"failed": failed}

    monkeypatch.setattr(main.uploader, "sync", sync)
    assert main.main() == exit_code
    assert calls == [("save", DOCUMENTS), ("sync", DOCUMENTS)]


@pytest.mark.parametrize("error", [requests.ConnectionError("mat mang"), RuntimeError("thieu bai")])
def test_failed_scrape_never_touches_the_store(monkeypatch, calls, error):
    def fail():
        raise error

    monkeypatch.setattr(main.scraper, "fetch_articles", fail)
    monkeypatch.setattr(main.uploader, "sync", lambda *_: pytest.fail("khong duoc sync"))
    assert main.main() == 1
    assert calls == []


def test_missing_key_stops_before_scraping(monkeypatch):
    monkeypatch.setattr(main.uploader, "load_dotenv", lambda: None)
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.setattr(main.scraper, "fetch_articles", lambda: pytest.fail("khong duoc scrape"))
    with pytest.raises(SystemExit) as stopped:
        main.main()
    assert stopped.value.code not in (0, None)
