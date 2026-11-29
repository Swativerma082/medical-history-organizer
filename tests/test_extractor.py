"""Mocked unit tests for app/extractor.py and scripts (never calls real API)."""

import json
from pathlib import Path
from types import SimpleNamespace

from google.genai import errors, types
import pytest

from app.extractor import (
    DEFAULT_TIMEOUT_SECONDS,
    ConfigurationError,
    ExtractionError,
    create_genai_client,
    extract_retry_after_seconds,
    extract_summary,
    load_fallback_models,
    load_settings,
)
from app.models import MedicalSummary
from scripts.check_key import check_key, list_generate_content_models
from scripts.run_extraction import run_batch

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture(autouse=True)
def _isolate_env_and_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Keep tests isolated from .env and give each test a fresh local cache directory."""
    monkeypatch.setattr("app.extractor.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr("app.extractor.DEFAULT_CACHE_DIR", tmp_path / "cache")
    monkeypatch.delenv("DEMO_MODE", raising=False)
    monkeypatch.delenv("GEMINI_FALLBACK_MODELS", raising=False)


class FakeModels:
    """Fake client.models implementing generate_content and list with scripted outcomes."""

    def __init__(
        self,
        outcomes: list[str | Exception] | None = None,
        listed_models: list[SimpleNamespace] | Exception | None = None,
    ) -> None:
        self._outcomes = list(outcomes or [])
        self._listed_models = listed_models
        self.calls: list[dict] = []

    def generate_content(self, *, model: str, contents, config=None) -> SimpleNamespace:
        self.calls.append({"model": model, "contents": contents, "config": config})
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)

    def list(self) -> list[SimpleNamespace]:
        if isinstance(self._listed_models, Exception):
            raise self._listed_models
        return list(self._listed_models or [])


class FakeClient:
    """Fake genai.Client replacement for offline tests."""

    def __init__(
        self,
        outcomes: list[str | Exception] | None = None,
        listed_models: list[SimpleNamespace] | Exception | None = None,
    ) -> None:
        self.models = FakeModels(outcomes=outcomes, listed_models=listed_models)


def _valid_summary_json(date_value: str | None = "2023-06-14") -> str:
    """Return minimal valid MedicalSummary JSON for test assertions."""
    payload = {
        "patient": {"name": "Arthur Pendelton", "age": 74, "sex": "M"},
        "conditions": [
            {
                "name": "Type 2 Diabetes Mellitus",
                "status": "active",
                "diagnosed_date": date_value,
                "confidence": "high",
                "source_document": "03_discharge_summary.txt",
                "source_quote": "Type 2 Diabetes Mellitus",
                "needs_review": False,
            }
        ],
        "medications": [],
        "allergies": [],
        "procedures": [],
        "lab_results": [],
        "critical_flags": [],
    }
    return json.dumps(payload)


def test_valid_response_parses() -> None:
    """A valid JSON response from the fake client parses into MedicalSummary."""
    client = FakeClient([_valid_summary_json()])
    result = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=client,
        model="fake-gemini-model",
        base_delay=0.0,
    )

    assert isinstance(result, MedicalSummary)
    assert result.patient.name == "Arthur Pendelton"
    assert result.conditions[0].diagnosed_date == "2023-06-14"
    assert result.demo_notice is None
    assert len(client.models.calls) == 1
    schema = client.models.calls[0]["config"].response_json_schema
    assert schema["title"] == "MedicalSummary"
    assert "demo_notice" not in schema["properties"]
    assert "additionalProperties" not in str(schema)


def test_image_file_sends_image_part() -> None:
    """PNG/JPG files are sent as binary image Parts via types.Part.from_bytes."""
    client = FakeClient([_valid_summary_json(date_value=None)])
    result = extract_summary(
        SAMPLES_DIR / "05_prescription_image.png",
        client=client,
        model="fake-gemini-model",
        base_delay=0.0,
    )

    assert isinstance(result, MedicalSummary)
    sent_contents = client.models.calls[0]["contents"]
    image_parts = [item for item in sent_contents if isinstance(item, types.Part)]
    assert len(image_parts) == 1
    assert image_parts[0].inline_data.mime_type == "image/png"


def test_invalid_date_triggers_one_retry() -> None:
    """An invalid date fails Pydantic validation and triggers one repair retry."""
    bad_json = _valid_summary_json(date_value="06/14/2023")
    good_json = _valid_summary_json(date_value="2023-06-14")
    client = FakeClient([bad_json, good_json])

    result = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=client,
        model="fake-gemini-model",
        base_delay=0.0,
    )

    assert isinstance(result, MedicalSummary)
    assert result.conditions[0].diagnosed_date == "2023-06-14"
    assert len(client.models.calls) == 2
    retry_prompt = client.models.calls[1]["contents"][-1]
    assert "Validation error" in retry_prompt


def test_repeated_failure_returns_error() -> None:
    """Two consecutive validation failures return an ExtractionError instead of crashing."""
    bad_json = _valid_summary_json(date_value="not-a-date")
    client = FakeClient([bad_json, bad_json])

    result = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=client,
        model="fake-gemini-model",
        base_delay=0.0,
    )

    assert isinstance(result, ExtractionError)
    assert result.source_document == "03_discharge_summary.txt"
    assert "failed after retry" in result.error.lower()
    assert len(client.models.calls) == 2


def test_429_uses_retry_after_hint_from_header_and_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """429 waits for any Retry-After header or message/details hint when present."""
    sleep_calls: list[float] = []
    monkeypatch.setattr("app.extractor.time.sleep", sleep_calls.append)

    header_resp = SimpleNamespace(headers={"Retry-After": "15"})
    header_err = errors.APIError(
        429,
        {"error": {"message": "Quota exceeded"}},
        response=header_resp,
    )
    msg_err = errors.APIError(
        429,
        {"error": {"message": "Rate limit exceeded. Please retry in 7.5s."}},
    )
    assert extract_retry_after_seconds(header_err) == 15.0
    assert extract_retry_after_seconds(msg_err) == 7.5

    client = FakeClient([header_err, msg_err, _valid_summary_json()])
    result = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=client,
        model="fake-gemini-model",
    )

    assert isinstance(result, MedicalSummary)
    assert len(client.models.calls) == 3
    assert sleep_calls == [15.0, 7.5]


def test_429_exhausted_shows_clear_demo_mode_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When 429 persists after 3 retries, the error suggests DEMO_MODE=1."""
    sleep_calls: list[float] = []
    monkeypatch.setattr("app.extractor.time.sleep", sleep_calls.append)
    monkeypatch.setattr("app.extractor.random.uniform", lambda low, high: (low + high) / 2)

    err_429 = errors.APIError(429, {"error": {"message": "Resource exhausted"}})

    failing_client = FakeClient([err_429] * 4)
    result = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=failing_client,
        model="fake-gemini-model",
    )

    assert isinstance(result, ExtractionError)
    assert len(failing_client.models.calls) == 4
    assert sleep_calls == [2.5, 5.0, 10.0]
    assert "Daily or per-minute limit reached, try again later or use DEMO_MODE=1" in result.error


@pytest.mark.parametrize("status_code", [429, 500, 503, 504])
def test_transient_errors_retry_up_to_three_times_with_backoff_and_jitter(
    status_code: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """503/429/500/504 retry up to 3 times with exponential backoff + jitter."""
    sleep_calls: list[float] = []
    monkeypatch.setattr("app.extractor.time.sleep", sleep_calls.append)
    monkeypatch.setattr("app.extractor.random.uniform", lambda low, high: (low + high) / 2)

    transient_error = errors.APIError(status_code, {"error": {"message": "Temporary error"}})

    # Succeeds on 4th attempt (after 3 retries).
    recovering_client = FakeClient(
        [transient_error, transient_error, transient_error, _valid_summary_json()]
    )
    recovered = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=recovering_client,
        model="fake-gemini-model",
    )
    assert isinstance(recovered, MedicalSummary)
    assert len(recovering_client.models.calls) == 4
    # base_delay=2.0 -> exponential [2, 4, 8] + midpoint jitter [0.5, 1, 2] = [2.5, 5.0, 10.0]
    assert sleep_calls == [2.5, 5.0, 10.0]

    stdout = capsys.readouterr().out.lower()
    assert "service busy, retrying" in stdout

    sleep_calls.clear()
    failing_client = FakeClient([transient_error] * 4)
    failed = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=failing_client,
        model="fake-gemini-model",
        use_cache=False,
    )
    assert isinstance(failed, ExtractionError)
    assert len(failing_client.models.calls) == 4
    assert sleep_calls == [2.5, 5.0, 10.0]
    assert str(status_code) in failed.error


@pytest.mark.parametrize("status_code", [400, 401, 403, 404])
def test_non_retryable_errors_do_not_retry(
    status_code: int,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """400/401/403/404 never retry and never leak secrets."""
    fake_secret = "fake-key-for-tests"
    api_error = errors.APIError(
        status_code,
        {"error": {"message": f"Failure with {fake_secret}"}},
    )
    client = FakeClient([api_error])

    result = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=client,
        model="fake-gemini-model",
        fallback_models=["fallback-model-1"],
    )

    assert isinstance(result, ExtractionError)
    assert len(client.models.calls) == 1
    assert fake_secret not in result.error
    assert fake_secret not in (result.details or "")

    if status_code in {400, 401, 403}:
        assert "api key may be wrong or missing" in result.error.lower()
    else:
        assert "gemini_model name may be wrong" in result.error.lower()

    exit_code = check_key(client=FakeClient([api_error]), model="fake-gemini-model")
    captured = capsys.readouterr().out
    assert exit_code == 1
    assert fake_secret not in captured


def test_503_uses_fallback_models_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """When primary model keeps failing with 503, each fallback model is tried in order."""
    monkeypatch.setattr("app.extractor.time.sleep", lambda _: None)
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", " fallback-a , fallback-b , primary-model ")

    assert load_fallback_models("primary-model") == ["fallback-a", "fallback-b"]

    err_503 = errors.APIError(503, {"error": {"message": "Model overloaded"}})
    # 4 attempts on primary-model (all 503), 4 attempts on fallback-a (all 503),
    # then 1st attempt on fallback-b succeeds.
    outcomes: list[str | Exception] = [err_503] * 8 + [_valid_summary_json()]
    client = FakeClient(outcomes)

    result = extract_summary(
        SAMPLES_DIR / "03_discharge_summary.txt",
        client=client,
        model="primary-model",
        base_delay=0.0,
    )

    assert isinstance(result, MedicalSummary)
    models_called = [call["model"] for call in client.models.calls]
    assert models_called == (
        ["primary-model"] * 4 + ["fallback-a"] * 4 + ["fallback-b"]
    )


def test_cache_prevents_resending_identical_document(tmp_path: Path) -> None:
    """Successful extractions are cached by file content hash; errors are not cached."""
    file_a = tmp_path / "note_a.txt"
    file_b = tmp_path / "note_copy.txt"
    content = "Arthur Pendelton, 74M, Type 2 Diabetes, Penicillin allergy."
    file_a.write_text(content, encoding="utf-8")
    file_b.write_text(content, encoding="utf-8")

    cache_dir = tmp_path / "my_cache"
    client = FakeClient([_valid_summary_json()])

    first = extract_summary(
        file_a,
        client=client,
        model="fake-gemini-model",
        base_delay=0.0,
        cache_dir=cache_dir,
    )
    second = extract_summary(
        file_b,
        client=client,
        model="fake-gemini-model",
        base_delay=0.0,
        cache_dir=cache_dir,
    )

    assert isinstance(first, MedicalSummary)
    assert isinstance(second, MedicalSummary)
    assert second == first
    assert len(client.models.calls) == 1

    # Failed extraction is NOT cached.
    bad_file = tmp_path / "bad_note.txt"
    bad_file.write_text("Different content", encoding="utf-8")
    err_client = FakeClient([errors.APIError(404, {"error": {"message": "Missing"}})])
    failed = extract_summary(
        bad_file,
        client=err_client,
        model="bad-model",
        cache_dir=cache_dir,
    )
    assert isinstance(failed, ExtractionError)
    assert len(list(cache_dir.glob("*.json"))) == 1


def test_batch_run_waits_between_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Batch runs sleep between files (len(files) - 1 pauses)."""
    sleep_calls: list[float] = []
    monkeypatch.setattr("scripts.run_extraction.time.sleep", sleep_calls.append)

    files = [tmp_path / "1.txt", tmp_path / "2.txt", tmp_path / "3.txt"]
    seen_files: list[Path] = []

    def fake_extract(path: Path) -> MedicalSummary:
        seen_files.append(path)
        return MedicalSummary.model_validate_json(_valid_summary_json())

    results = run_batch(files, delay_seconds=1.5, extractor_fn=fake_extract)

    assert seen_files == files
    assert len(results) == 3
    assert sleep_calls == [1.5, 1.5]


def test_client_sets_60_second_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_genai_client configures a 60-second (60000 ms) HTTP timeout."""
    captured_kwargs: dict = {}

    class DummyClient:
        def __init__(self, **kwargs) -> None:
            captured_kwargs.update(kwargs)

    monkeypatch.setattr("app.extractor.genai.Client", DummyClient)
    create_genai_client("fake-key-value")

    assert DEFAULT_TIMEOUT_SECONDS == 60
    assert captured_kwargs["http_options"].timeout == 60_000


def test_list_models_prints_only_generate_content_models(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--list-models lists only models supporting generateContent and never prints keys."""
    fake_models = [
        SimpleNamespace(
            name="models/gemini-2.5-flash",
            supported_actions=["generateContent", "countTokens"],
        ),
        SimpleNamespace(
            name="models/text-embedding-004",
            supported_actions=["embedContent"],
        ),
        SimpleNamespace(
            name="models/gemini-2.5-pro",
            supported_actions=["generateContent"],
        ),
    ]
    client = FakeClient(listed_models=fake_models)

    exit_code = list_generate_content_models(client=client)
    stdout = capsys.readouterr().out

    assert exit_code == 0
    assert "models/gemini-2.5-flash" in stdout
    assert "models/gemini-2.5-pro" in stdout
    assert "text-embedding-004" not in stdout


def test_demo_mode_returns_expected_sample_without_calling_gemini(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """DEMO_MODE=1 returns matching samples/expected/ JSON labelled as demo data."""
    monkeypatch.setenv("DEMO_MODE", "1")

    result = extract_summary(SAMPLES_DIR / "03_discharge_summary.txt")
    captured = capsys.readouterr()

    assert isinstance(result, MedicalSummary)
    assert result.patient.name == "Arthur Pendelton"
    assert result.demo_notice is not None
    assert "DEMO DATA" in result.demo_notice
    assert "DEMO MODE" in captured.err

    missing_demo = extract_summary(SAMPLES_DIR / "01_prescription.txt")
    assert isinstance(missing_demo, ExtractionError)
    assert "demo" in missing_demo.error.lower()


def test_check_key_prints_success_when_ok() -> None:
    """check_key prints 'API key works' and exits 0 when Gemini replies."""
    exit_code = check_key(client=FakeClient(["OK"]), model="fake-gemini-model")
    assert exit_code == 0


def test_missing_env_vars_give_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing GEMINI_API_KEY or GEMINI_MODEL raises ConfigurationError clearly."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    with pytest.raises(ConfigurationError) as exc_info:
        load_settings()

    message = str(exc_info.value)
    assert "GEMINI_API_KEY" in message
    assert "GEMINI_MODEL" in message

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-value")
    with pytest.raises(ConfigurationError) as model_exc:
        extract_summary(SAMPLES_DIR / "03_discharge_summary.txt")

    assert "GEMINI_MODEL" in str(model_exc.value)
    assert "dummy-test-value" not in str(model_exc.value)
