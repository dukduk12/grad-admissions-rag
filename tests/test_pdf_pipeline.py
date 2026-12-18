import pymupdf
import pytest

from backend.admissions.infrastructure.pdf_pipeline import extract_pages, read_manifest


def test_curated_rounds_have_distinct_official_pdf_urls():
    rounds = read_manifest()
    assert len(rounds) == 4
    assert "snu-2026-spring" in rounds
    assert len({item["pdf_url"] for item in rounds.values()}) == len(rounds)
    assert all(item["pdf_url"].startswith("https://") for item in rounds.values())


def test_extracts_text_with_page_numbers():
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 780), "\n".join(["Graduate admission requirements are listed on this page."] * 30), fontsize=10)
    pages, count = extract_pages(pdf.tobytes())
    assert count == 1
    assert pages[0][0] == 1
    assert "Graduate admission" in pages[0][1]


def test_rejects_non_pdf():
    with pytest.raises(ValueError, match="not a PDF"):
        extract_pages(b"<html>not pdf</html>")
