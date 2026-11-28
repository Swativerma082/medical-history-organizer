"""Verify GEMINI_API_KEY or list models supporting generateContent.

Never prints the API key. Run from the project root:
    python scripts/check_key.py
    python scripts/check_key.py --list-models
"""

import argparse
from pathlib import Path
import sys
from typing import Any, Optional

from google.genai import errors

# Allow running directly via `python scripts/check_key.py`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.extractor import (
    DEFAULT_BASE_RETRY_DELAY,
    MAX_TRANSIENT_RETRIES,
    ConfigurationError,
    call_gemini_with_retry,
    create_genai_client,
    format_api_error,
    load_api_key,
    load_settings,
)


def list_generate_content_models(*, client: Any = None) -> int:
    """List available Gemini model names that support generateContent."""
    if client is None:
        try:
            api_key = load_api_key()
        except ConfigurationError as exc:
            print(f"Configuration error: {exc}")
            return 1
        client = create_genai_client(api_key)

    try:
        models = list(client.models.list())
    except errors.APIError as exc:
        print(format_api_error(exc))
        return 1
    except Exception as exc:
        print(f"Request failed ({type(exc).__name__}): check your internet connection.")
        return 1

    supported_names = [
        item.name
        for item in models
        if getattr(item, "name", None)
        and "generateContent" in (getattr(item, "supported_actions", None) or [])
    ]

    if not supported_names:
        print("No models supporting generateContent were returned.")
        return 1

    print("Models supporting generateContent:")
    for name in supported_names:
        print(f"  - {name}")
    return 0


def check_key(
    *,
    client: Any = None,
    model: Optional[str] = None,
    base_delay: float = DEFAULT_BASE_RETRY_DELAY,
    max_retries: int = MAX_TRANSIENT_RETRIES,
) -> int:
    """Run one tiny Gemini request and print a clear, secret-free status message."""
    if client is None or model is None:
        try:
            api_key, env_model = load_settings()
        except ConfigurationError as exc:
            print(f"Configuration error: {exc}")
            return 1
        if client is None:
            client = create_genai_client(api_key)
        if model is None:
            model = env_model

    try:
        text = call_gemini_with_retry(
            client,
            model,
            "Reply with the single word: OK",
            base_delay=base_delay,
            max_retries=max_retries,
        )
        if text.strip():
            print("API key works")
            return 0
        print("Error: Gemini returned an empty response.")
        return 1
    except RuntimeError as exc:
        print(str(exc))
        return 1
    except Exception as exc:
        print(f"Request failed ({type(exc).__name__}): check your internet connection.")
        return 1


def parse_args() -> argparse.Namespace:
    """Parse CLI options for check_key.py."""
    parser = argparse.ArgumentParser(
        description="Verify GEMINI_API_KEY or list models supporting generateContent."
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="List available model names that support generateContent.",
    )
    return parser.parse_args()


def main() -> int:
    """CLI entrypoint."""
    args = parse_args()
    if args.list_models:
        return list_generate_content_models()
    return check_key()


if __name__ == "__main__":
    raise SystemExit(main())
