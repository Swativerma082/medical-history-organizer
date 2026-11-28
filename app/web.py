"""Small Flask web app that shows the ER-ready summary."""

from pathlib import Path

from flask import Flask, render_template, request

from app.extractor import ConfigurationError, is_demo_mode
from app.summary import summarize_files, to_plain_text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = PROJECT_ROOT / "samples"
ALLOWED_SUFFIXES = {".txt", ".md", ".png", ".jpg", ".jpeg"}
MAX_FILES = 6  # keeps live Gemini usage small

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
    "base-uri 'self'; form-action 'self'"
)


def list_sample_files() -> list[Path]:
    """List the sample documents users may choose from."""
    if not SAMPLES_DIR.is_dir():
        return []
    return sorted(
        path
        for path in SAMPLES_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in ALLOWED_SUFFIXES
    )


def create_app() -> Flask:
    """Build the Flask application."""
    app = Flask(__name__)

    @app.after_request
    def add_security_headers(response):
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def render_index(message: str | None = None, status: int = 200):
        files = [path.name for path in list_sample_files()]
        page = render_template("index.html", files=files, demo=is_demo_mode(), message=message)
        return page, status

    @app.get("/")
    def index():
        return render_index()

    @app.post("/summary")
    def build_summary():
        allowed = {path.name: path for path in list_sample_files()}
        chosen = request.form.getlist("files")

        if not chosen:
            return render_index("Please choose at least one document.", 400)
        # Only names from our own sample list are accepted (blocks path tricks).
        if len(chosen) > MAX_FILES or any(name not in allowed for name in chosen):
            return render_index("One or more selected documents are not valid.", 400)

        try:
            er, failures = summarize_files([allowed[name] for name in chosen])
        except ConfigurationError as exc:
            return render_index(str(exc), 500)

        text = to_plain_text(er) if er else ""
        page = render_template(
            "summary.html", er=er, failures=failures, text=text, demo=is_demo_mode()
        )
        return page

    return app