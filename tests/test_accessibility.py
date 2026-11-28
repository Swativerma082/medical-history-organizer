"""Automated accessibility checks for the main pages (standard library only)."""

from html.parser import HTMLParser

import pytest

from app import web
from app.models import MedicalSummary, Medication


class PageAudit(HTMLParser):
    """Collects the facts we check about a page."""

    def __init__(self):
        super().__init__()
        self.lang = None
        self.title_text = ""
        self._in_title = False
        self.h1_count = 0
        self.input_ids = []
        self.unlabeled_inputs = 0
        self.label_targets = set()
        self.ids = set()
        self.tables = 0
        self.scoped_headers = 0
        self.images_without_alt = 0
        self.first_link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "html":
            self.lang = attrs.get("lang")
        elif tag == "title":
            self._in_title = True
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "label" and attrs.get("for"):
            self.label_targets.add(attrs["for"])
        elif tag == "input" and attrs.get("type") not in ("hidden", "submit", "button"):
            if "aria-label" in attrs:
                pass
            elif "id" in attrs:
                self.input_ids.append(attrs["id"])
            else:
                self.unlabeled_inputs += 1
        elif tag == "table":
            self.tables += 1
        elif tag == "th" and attrs.get("scope"):
            self.scoped_headers += 1
        elif tag == "img" and "alt" not in attrs:
            self.images_without_alt += 1
        elif tag == "a" and self.first_link is None:
            self.first_link = (attrs.get("class"), attrs.get("href"))

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title_text += data


def assert_accessible(html: str) -> None:
    audit = PageAudit()
    audit.feed(html)
    assert audit.lang == "en", "page needs a lang attribute"
    assert audit.title_text.strip(), "page needs a title"
    assert audit.h1_count == 1, "page needs exactly one h1"
    assert audit.unlabeled_inputs == 0, "every input needs an id and a label"
    assert set(audit.input_ids) <= audit.label_targets, "every input needs a matching label"
    assert audit.images_without_alt == 0, "images need alt text"
    assert audit.scoped_headers >= audit.tables, "tables need header cells with scope"
    assert audit.first_link == ("skip-link", "#main"), "first link must be the skip link"
    assert "main" in audit.ids, "page needs a main landmark with id=main"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    (tmp_path / "note.txt").write_text("fake note", encoding="utf-8")
    monkeypatch.setattr(web, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(web, "is_demo_mode", lambda: False)
    return web.create_app().test_client()


def _extract_returning(monkeypatch, dose):
    med = Medication(name="Warfarin", dose=dose, confidence="high", source_document="note.txt")
    monkeypatch.setattr(
        web, "extract_files", lambda paths, **kwargs: ([MedicalSummary(medications=[med])], [])
    )


def test_index_page_is_accessible(client):
    assert_accessible(client.get("/").get_data(as_text=True))


def test_review_page_is_accessible(client, monkeypatch):
    _extract_returning(monkeypatch, None)
    page = client.post("/summary", data={"files": ["note.txt"]}, follow_redirects=True)
    assert_accessible(page.get_data(as_text=True))


def test_summary_page_is_accessible(client, monkeypatch):
    _extract_returning(monkeypatch, "5 mg")
    page = client.post("/summary", data={"files": ["note.txt"]})
    assert_accessible(page.get_data(as_text=True))