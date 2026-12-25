"""Test bo chuyen HTML -> Markdown bang HTML mau, khong goi mang."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from kestrel import scraper


def article(body, article_id=123, name="How-To-Test", updated_at="2026-01-01T00:00:00Z"):
    return {
        "id": article_id,
        "title": "How To Test",
        "html_url": f"https://support.optisigns.com/hc/en-us/articles/{article_id}-{name}",
        "updated_at": updated_at,
        "draft": False,
        "body": body,
    }


def convert(body):
    """Chi lay phan than bai, bo tieu de va dong Article URL."""
    return scraper.to_markdown(article(body)).split("\n\n", 2)[2].strip()


def test_file_starts_with_title_and_article_url():
    markdown = scraper.to_markdown(article("<p>Hi</p>"))
    assert markdown == (
        "# How To Test\n\n"
        "Article URL: https://support.optisigns.com/hc/en-us/articles/123-How-To-Test\n\n"
        "Hi\n"
    )


def test_code_block_keeps_line_breaks_and_indentation():
    body = "<pre>const a = {<br>  <span>b</span>: '&lt;ID&gt;'<br>};</pre>"
    assert convert(body) == "```\nconst a = {\n  b: '<ID>'\n};\n```"


def test_blank_lines_inside_code_are_kept():
    assert convert("<pre>a\n\n\nb</pre>") == "```\na\n\n\nb\n```"


def test_single_column_table_becomes_callout():
    body = "<table><tr><td><strong>NOTE</strong></td></tr><tr><td>Be careful.</td></tr></table>"
    assert convert(body) == "> **NOTE**\n>\n> Be careful."


def test_data_table_uses_first_row_as_header_and_escapes_pipes():
    body = "<table><tr><td>A</td><td>B</td></tr><tr><td>x|y</td><td>2</td></tr></table>"
    assert convert(body) == "| A | B |\n| --- | --- |\n| x\\|y | 2 |"


def test_toc_links_point_to_heading_slugs():
    body = '<a href="#Need">Go</a><p><a name="Need"></a></p><h2>What You\'ll Need</h2>'
    assert convert(body) == "[Go](#what-youll-need)\n\n## What You'll Need"


@pytest.mark.parametrize("href", ["/hc/en-us/articles/1", "../guide", "https://example.com/a?b=1"])
def test_relative_and_absolute_links_are_unchanged(href):
    assert convert(f'<p><a href="{href}">Link</a></p>') == f"[Link]({href})"


def test_bare_email_link_gets_mailto():
    assert convert('<a href="a@b.com">Mail</a>') == "[Mail](mailto:a@b.com)"


def test_headings_are_cleaned_and_h1_is_reserved_for_title():
    body = "<h1><strong>One</strong></h1><h2>&nbsp;</h2><h2>Two</h2>"
    assert convert(body) == "## One\n\n### Two"


def test_image_inside_heading_keeps_its_url():
    assert convert('<h3><strong><img src="https://x/1" alt="Pic"></strong></h3>') in (
        "![Pic](https://x/1)",
        "**![Pic](https://x/1)**",
    )


def test_embed_becomes_absolute_link():
    body = '<iframe src="//www.youtube.com/embed/x"></iframe>'
    assert convert(body) == "[Embedded video](https://www.youtube.com/embed/x)"


def test_placeholder_outside_code_is_escaped():
    assert convert("<p>Use &lt;your tenant&gt; here</p>") == r"Use \<your tenant> here"


def test_only_ambiguous_underscores_are_escaped():
    assert convert("<p>grant_type and _x_</p>") == r"grant_type and \_x\_"


def test_unescaped_placeholder_is_restored():
    assert convert('<p>Hi <your name="name"></your>.</p>') == r"Hi \<your name>."


def test_broken_bold_is_repaired():
    body = "<p><strong>a</strong><strong>b</strong> c<strong>.</strong></p>"
    assert convert(body) == "**ab** c."


def test_promo_footer_removed_but_support_contact_kept():
    body = (
        "<p>Done.</p><h3>That’s all!</h3><p>OptiSigns is the leader in "
        '<a href="https://www.optisigns.com/">digital signage software</a>. Contact us.</p>'
    )
    assert convert(body) == "Done.\n\nContact us."


def test_hash_ignores_metadata_only_updates():
    old = scraper.build_documents([article("<p>Same</p>")])["123"]
    touched = scraper.build_documents([article("<p>Same</p>", updated_at="2026-02-02")])["123"]
    edited = scraper.build_documents([article("<p>New</p>")])["123"]
    assert old["content_hash"] == touched["content_hash"] != edited["content_hash"]


def test_duplicate_or_missing_slug_falls_back_to_id():
    documents = scraper.build_documents(
        [article("a", 1, "Same"), article("b", 2, "Same"), article("c", 3, "")]
    )
    assert [d["slug"] for d in documents.values()] == ["same", "same-2", "3"]


def test_save_writes_state_and_removes_stale_files(tmp_path):
    scraper.save(scraper.build_documents([article("a", 1, "Old")]), tmp_path)
    scraper.save(scraper.build_documents([article("a", 1, "New")]), tmp_path)
    assert [p.name for p in (tmp_path / "articles").iterdir()] == ["new.md"]
    state = json.loads((tmp_path / "state.json").read_text())
    assert set(state["1"]) == {"id", "slug", "updated_at", "content_hash"}


def test_failed_scrape_keeps_old_data(monkeypatch):
    def fail():
        raise RuntimeError("Chi tai duoc 10/399 bai")

    monkeypatch.setattr(scraper, "fetch_articles", fail)
    monkeypatch.setattr(scraper, "save", lambda *_: pytest.fail("khong duoc ghi de"))
    assert scraper.main() == 1
