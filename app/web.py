"""Flask web app: choose or upload documents, check uncertain facts, view the summary."""

import tempfile
from pathlib import Path

from flask import Flask, redirect, render_template, request, url_for

from app.extractor import ConfigurationError, is_demo_mode
from app.merge import merge_summaries
from app.review import (
    apply_decisions,
    discard_pending,
    get_pending,
    list_review_items,
    store_pending,
)
from app.summary import extract_files, finalize_summary, find_duplicate_therapy, to_plain_text
from app.uploads import ALLOWED_SUFFIXES, MAX_FILES, UploadError, save_uploads

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = PROJECT_ROOT / "samples"
MAX_REQUEST_BYTES = 8 * 1024 * 1024  # whole upload request, all files together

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
    app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES

    @app.after_request
    def add_security_headers(response):
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"  # medical data should not be cached
        return response

    def render_index(message: str | None = None, status: int = 200):
        files = [path.name for path in list_sample_files()]
        page = render_template("index.html", files=files, demo=is_demo_mode(), message=message)
        return page, status

    def show_summary(merged, duplicates, failures, confirmed=0, removed=0):
        er = finalize_summary(merged, duplicates)
        return render_template(
            "summary.html",
            er=er,
            failures=failures,
            text=to_plain_text(er),
            demo=is_demo_mode(),
            confirmed=confirmed,
            removed=removed,
        )

    @app.errorhandler(413)
    def too_large(_error):
        return render_index(
            "That upload is too large. Keep each file under 2 MB and the total under 8 MB.",
            413,
        )

    @app.get("/")
    def index():
        return render_index()

    @app.post("/summary")
    def build_summary():
        samples = {path.name: path for path in list_sample_files()}
        chosen = request.form.getlist("files")
        uploads = [f for f in request.files.getlist("uploads") if f and f.filename]

        if not chosen and not uploads:
            return render_index("Please choose or upload at least one document.", 400)
        # Only names from our own sample list are accepted (blocks path tricks).
        if any(name not in samples for name in chosen):
            return render_index("One or more selected documents are not valid.", 400)
        if len(chosen) + len(uploads) > MAX_FILES:
            return render_index(f"Please use at most {MAX_FILES} documents at once.", 400)
        if uploads and not is_demo_mode() and request.form.get("consent") != "yes":
            return render_index(
                "Please tick the box to confirm the files contain no real patient information.",
                400,
            )

        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                paths = [samples[name] for name in chosen]
                if uploads:
                    paths += save_uploads(uploads, Path(temp_dir))
                # Uploaded files are never cached on disk.
                summaries, failures = extract_files(paths, use_cache=not uploads)
        except UploadError as exc:
            return render_index(str(exc), 400)
        except ConfigurationError as exc:
            return render_index(str(exc), 500)

        if not summaries:
            return render_template(
                "summary.html",
                er=None,
                failures=failures,
                text="",
                demo=is_demo_mode(),
                confirmed=0,
                removed=0,
            )

        merged = merge_summaries(summaries)
        duplicates = find_duplicate_therapy(summaries)
        if list_review_items(merged):
            token = store_pending(merged, duplicates, failures)
            return redirect(url_for("review_page", token=token), code=303)
        return show_summary(merged, duplicates, failures)

    @app.get("/review/<token>")
    def review_page(token):
        pending = get_pending(token)
        if pending is None:
            return render_index("That review has expired. Please start again.", 404)
        return render_template(
            "review.html",
            items=list_review_items(pending.merged),
            token=token,
            failures=pending.failures,
            demo=is_demo_mode(),
        )

    @app.post("/review/<token>")
    def finish_review(token):
        pending = get_pending(token)
        if pending is None:
            return render_index("That review has expired. Please start again.", 404)

        decisions: dict[str, str] = {}
        doses: dict[str, str] = {}
        for name, value in request.form.items():
            if name.startswith("decision-"):
                decisions[name[len("decision-"):]] = value
            elif name.startswith("dose-"):
                doses[name[len("dose-"):]] = value

        reviewed, confirmed, removed = apply_decisions(pending.merged, decisions, doses)
        discard_pending(token)
        return show_summary(
            reviewed, pending.duplicate_warnings, pending.failures, confirmed, removed
        )

    return app