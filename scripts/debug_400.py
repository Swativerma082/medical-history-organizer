"""Diagnose a Gemini error: is it the key/model, or the schema?"""

from google.genai import errors, types

from app.extractor import _gemini_schema, create_genai_client, load_settings


def attempt(label, client, model, **config):
    """Make one tiny request and print the result (never the key)."""
    try:
        client.models.generate_content(
            model=model,
            contents="Reply with the single word: ok",
            config=types.GenerateContentConfig(**config) if config else None,
        )
        print(f"{label}: OK")
    except errors.APIError as exc:
        print(f"{label}: FAILED (status {exc.code})")
        print("  message:", str(getattr(exc, "message", exc))[:500])


def main():
    api_key, model = load_settings()
    client = create_genai_client(api_key)
    print("Model:", model)
    attempt("1. plain request", client, model)
    attempt("2. JSON mode", client, model, response_mime_type="application/json")
    attempt(
        "3. with MedicalSummary schema",
        client,
        model,
        response_mime_type="application/json",
        response_json_schema=_gemini_schema(),
    )


if __name__ == "__main__":
    main()