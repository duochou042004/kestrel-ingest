"""Test chunking va delta sync bang client gia, khong goi mang."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import types

sys.path.insert(0, str(Path(__file__).parent.parent))

from kestrel import uploader

URL = "Article URL: https://support.optisigns.com/hc/en-us/articles/1-A"


def document(article_id, content_hash="h1"):
    return {
        "id": article_id,
        "slug": f"article-{article_id}",
        "content_hash": content_hash,
        "markdown": f"# Title\n\n{URL}\n\nBody\n",
    }


def remote(name, article_id, content_hash="h1", state="STATE_ACTIVE"):
    return types.Document(
        name=name,
        state=state,
        custom_metadata=[
            types.CustomMetadata(key="article_id", string_value=article_id),
            types.CustomMetadata(key="content_hash", string_value=content_hash),
        ],
    )


class FakeStores:
    def __init__(self, remote_docs, broken=()):
        self.uploaded, self.deleted, self.broken = [], [], broken
        self.documents = SimpleNamespace(
            list=lambda parent: remote_docs,
            delete=lambda name, config: self.deleted.append(name),
        )

    def list(self):
        return [SimpleNamespace(name="stores/1", display_name=uploader.STORE_NAME)]

    def upload_to_file_search_store(self, file, file_search_store_name, config):
        if config["display_name"] in self.broken:
            raise RuntimeError("503")
        self.uploaded.append(config["display_name"])
        return SimpleNamespace(done=True, error=None)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(uploader.time, "sleep", lambda _: None)


# So lieu do that tren API: (so tu, size, overlap, so chunk)
@pytest.mark.parametrize(
    "words, size, overlap, expected",
    [(1298, 300, 50, 5), (4856, 300, 50, 20), (1298, 200, 0, 7), (4856, 200, 0, 25), (38, 300, 50, 1)],
)
def test_count_chunks_matches_measured_api_behaviour(monkeypatch, words, size, overlap, expected):
    monkeypatch.setattr(uploader, "CHUNK_SIZE", size)
    monkeypatch.setattr(uploader, "CHUNK_OVERLAP", overlap)
    assert uploader.count_chunks("w " * words) == expected


def test_url_repeated_per_section_but_not_inside_code():
    markdown = f"# T\n\n{URL}\n\nIntro\n\n## One\n\nText\n\n```\n## comment\n\nx\n```\n\n## Two\n\nEnd\n"
    text = uploader.prepare_text(markdown)
    assert text.endswith(f"End\n\n{URL}\n")
    assert f"{URL}\n\n## One" in text and f"{URL}\n\n## Two" in text
    assert "```\n## comment\n\nx\n```" in text


def test_every_chunk_of_a_long_section_has_the_url():
    markdown = f"# T\n\n{URL}\n\n" + "\n\n".join(["word " * 40] * 50)
    words = uploader.prepare_text(markdown).split()
    step = uploader.CHUNK_SIZE - uploader.CHUNK_OVERLAP
    for start in range(0, len(words) - uploader.CHUNK_OVERLAP, step):
        assert "Article URL: https://" in " ".join(words[start : start + uploader.CHUNK_SIZE])


def test_sync_uploads_only_the_delta():
    stores = FakeStores([remote("d1", "1"), remote("d2", "2", "old"), remote("d9", "9")])
    documents = {"1": document(1), "2": document(2), "3": document(3)}
    counts = uploader.sync(SimpleNamespace(file_search_stores=stores), documents)
    assert counts == {"added": 1, "updated": 1, "skipped": 1, "removed": 1, "failed": 0}
    assert sorted(stores.uploaded) == ["article-2", "article-3"]
    assert sorted(stores.deleted) == ["d2", "d9"]


def test_failed_update_keeps_the_old_version():
    stores = FakeStores([remote("d1", "1", "old")], broken=["article-1"])
    counts = uploader.sync(SimpleNamespace(file_search_stores=stores), {"1": document(1)})
    assert counts["failed"] == 1 and counts["updated"] == 0
    assert stores.deleted == []


def test_duplicates_and_failed_documents_are_cleaned_up():
    docs = [remote("d1", "1"), remote("d1b", "1"), remote("d2", "2", state="STATE_FAILED")]
    plan = uploader.plan_changes({"1": document(1), "2": document(2)}, docs)
    assert plan["skipped"] == ["1"] and plan["added"] == ["2"]
    assert plan["old_names"] == {"1": ["d1b"], "2": ["d2"]}
