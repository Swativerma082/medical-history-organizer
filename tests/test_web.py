"""Tests for the Flask pages (no Gemini calls)."""

import pytest

from app import web
from app.models import MedicalSummary, Medication
from app.summary import build_er_summary


@pytest.fixture()
def client(tmp_path, monkeypatch):
    (tmp_path / "note.txt").write_text("fake note", encoding="utf-8")
    monkeypatch.setattr(web, "SAMPLES_DIR", tmp_path)
    return web.create_app().test_client()


def test_index_lists_documents(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"note.txt" in response.data


def test_security_headers_are_set(client):
    response = client.get("/")
    assert "Content-Security-Policy" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_no_selection_is_rejected(client):
    assert client.post("/summary", data={}).status_code == 400


def test_path_traversal_is_rejected(client):
    response = client.post("/summary", data={"files": ["../.env"]})
    assert response.status_code == 400


def test_valid_selection_shows_summary(client, monkeypatch):
    med = Medication(name="Warfarin", dose="5 mg", confidence="high", source_document="note.txt")
    er = build_er_summary([MedicalSummary(medications=[med])])
    monkeypatch.setattr(web, "summarize_files", lambda paths: (er, []))
    response = client.post("/summary", data={"files": ["note.txt"]})
    assert response.status_code == 200
    assert b"Blood thinner" in response.data
    assert b"not medical advice" in response.data