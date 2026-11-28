"""Tests for the Flask pages (no Gemini calls)."""

import io

import pytest

from app import web
from app.models import MedicalSummary, Medication


@pytest.fixture()
def client(tmp_path, monkeypatch):
    (tmp_path / "note.txt").write_text("fake note", encoding="utf-8")
    monkeypatch.setattr(web, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(web, "is_demo_mode", lambda: False)
    return web.create_app().test_client()


def _warfarin(dose):
    return Medication(name="Warfarin", dose=dose, confidence="high", source_document="note.txt")


def _fake_extract(monkeypatch, *summaries):
    monkeypatch.setattr(web, "extract_files", lambda paths, **kwargs: (list(summaries), []))


def test_index_lists_documents_and_upload_field(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"note.txt" in response.data
    assert b'type="file"' in response.data


def test_security_headers_are_set(client):
    response = client.get("/")
    assert "Content-Security-Policy" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in response.headers["Cache-Control"]


def test_no_selection_is_rejected(client):
    assert client.post("/summary", data={}).status_code == 400


def test_path_traversal_is_rejected(client):
    response = client.post("/summary", data={"files": ["../.env"]})
    assert response.status_code == 400


def test_upload_requires_consent(client):
    data = {"uploads": (io.BytesIO(b"hello"), "mine.txt")}
    response = client.post("/summary", data=data, content_type="multipart/form-data")
    assert response.status_code == 400
    assert b"tick the box" in response.data


def test_unsupported_upload_type_is_rejected(client):
    data = {"uploads": (io.BytesIO(b"x"), "evil.exe"), "consent": "yes"}
    response = client.post("/summary", data=data, content_type="multipart/form-data")
    assert response.status_code == 400
    assert b"is not a supported file type" in response.data


def test_valid_selection_shows_summary(client, monkeypatch):
    _fake_extract(monkeypatch, MedicalSummary(medications=[_warfarin("5 mg")]))
    response = client.post("/summary", data={"files": ["note.txt"]})
    assert response.status_code == 200
    assert b"Blood thinner" in response.data
    assert b"not medical advice" in response.data


def test_valid_upload_with_consent_shows_summary(client, monkeypatch):
    _fake_extract(monkeypatch, MedicalSummary(medications=[_warfarin("5 mg")]))
    data = {"uploads": (io.BytesIO(b"hello"), "mine.txt"), "consent": "yes"}
    response = client.post("/summary", data=data, content_type="multipart/form-data")
    assert response.status_code == 200
    assert b"Blood thinner" in response.data


def test_flagged_items_lead_to_review_page(client, monkeypatch):
    _fake_extract(monkeypatch, MedicalSummary(medications=[_warfarin(None)]))
    response = client.post("/summary", data={"files": ["note.txt"]})
    assert response.status_code == 303
    assert "/review/" in response.headers["Location"]
    page = client.get(response.headers["Location"])
    assert page.status_code == 200
    assert b"Check these facts" in page.data
    assert b"dose not stated" in page.data


def test_finishing_review_applies_decisions(client, monkeypatch):
    _fake_extract(monkeypatch, MedicalSummary(medications=[_warfarin(None)]))
    url = client.post("/summary", data={"files": ["note.txt"]}).headers["Location"]
    done = client.post(
        url, data={"decision-medications-0": "confirm", "dose-medications-0": "5 mg"}
    )
    assert done.status_code == 200
    assert b"5 mg" in done.data
    assert b"1 item(s) confirmed by you" in done.data
    # A review link can be used only once.
    assert client.post(url, data={}).status_code == 404


def test_removed_item_is_dropped(client, monkeypatch):
    _fake_extract(monkeypatch, MedicalSummary(medications=[_warfarin(None)]))
    url = client.post("/summary", data={"files": ["note.txt"]}).headers["Location"]
    done = client.post(url, data={"decision-medications-0": "remove"})
    assert done.status_code == 200
    assert b"Warfarin" not in done.data


def test_unknown_review_token_gives_404(client):
    assert client.get("/review/doesnotexist").status_code == 404