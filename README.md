# Medical History Organizer

**Messy medical records in, a clear and verified emergency summary out.**

A Gemini-powered web app that turns scattered, unstructured medical documents (typed notes, scans, photos, abbreviated clinic notes) into a one-page summary a doctor can read in seconds.

## Chosen vertical: Societal Benefit

The challenge asks for an app that acts as a bridge between human intent and complex systems, taking unstructured, messy, real-world input and converting it into structured, verified, life-saving actions. This project applies that to one of the messiest real-world inputs there is: a person's medical history.

**Persona:** a caregiver looking after an elderly parent. The records are spread across old prescriptions, discharge summaries, lab reports and handwritten notes. In an emergency they have minutes, not hours, to tell the ER team about the allergies, the blood thinners, the stent and the diabetes.

**Life-saving action:** the app produces a prioritised ER summary. It puts critical flags first (blood thinners, severe allergies, implanted devices, diabetes), warns about possible drug interactions, and clearly marks every fact it is unsure about, instead of guessing.

## How it works

```mermaid
flowchart LR
  A[Messy documents] --> B[Safe upload checks]
  B --> C[Gemini extraction to JSON]
  C --> D[Strict validation]
  D --> E[Merge and conflict detection]
  E --> F[Rule-based flags and interaction checks]
  F --> G{Uncertain facts?}
  G -- yes --> H[Human review step]
  G -- no --> I[ER-ready summary]
  H --> I
```

1. **Input.** The user chooses sample documents or uploads their own (.txt, .md, .png, .jpg).
2. **Safe upload checks.** File type, size, real content, and file name are validated. Files are processed from a temporary folder that is deleted afterwards.
3. **Extraction.** Gemini reads each document (text or image) and returns JSON that must match a fixed schema.
4. **Validation.** The answer is checked again by strict Pydantic models. If it is invalid, the app retries once with the error included, then reports a clear failure instead of crashing.
5. **Merge.** Results from several documents are combined into one record. Duplicates are merged (brand and generic names count as the same drug), and disagreements are flagged, not silently resolved.
6. **Rules.** Fixed, readable rules build the critical flags and run the interaction checks.
7. **Review.** Anything uncertain goes to a "Check these facts" page, where a person confirms, removes, or leaves each item flagged.
8. **Summary.** The final page shows what an ER clinician needs first, with sources and a disclaimer. It can be printed or copied as plain text.

## Approach and logic

- **The AI reads; fixed rules decide.** Gemini only extracts facts from documents. The safety-critical outputs (critical flags and interaction warnings) come from deterministic, testable rules, not from the model. Gemini's own `critical_flags` field is ignored and rebuilt by the rules.
- **Never guess.** The schema allows missing values. A date or dose that is not clearly stated stays empty (`null`).
- **Every fact carries provenance.** Each item has a confidence level (high, medium or low), the source document, a short quote, a `needs_review` flag and an optional conflict note.
- **Low confidence forces review.** A low-confidence fact automatically becomes `needs_review`, so a shaky fact cannot look settled.
- **Conflicts are surfaced.** If two documents give different dates for the same event, the date is cleared, the item is flagged, and a note names both values and their sources.
- **A medicine without a dose is always flagged.** Confirming it in the review step does not clear the flag unless a dose is supplied.
- **A human stays in the loop.** The app never silently resolves uncertainty. Items stay flagged unless a person confirms them.
- **Untrusted input.** The extraction instructions tell the model to treat document text as data, never as commands.

### What the rules check

| Check | Examples |
|---|---|
| Blood thinners | warfarin, apixaban, rivaroxaban, dabigatran, heparin; antiplatelets such as aspirin and clopidogrel |
| Allergies | every documented allergy is flagged, including severity and reaction |
| Implants | stents, pacemakers, defibrillators, prosthetic valves |
| Diabetes and insulin | condition names and insulin use |
| Drug and drug interactions | warfarin with aspirin, warfarin with ibuprofen, clopidogrel with omeprazole |
| Drug and allergy | a penicillin allergy with amoxicillin, ampicillin or amoxicillin-clavulanate |
| Duplicate therapy | the same drug listed under a brand and a generic name (for example Coumadin and warfarin) |

The interaction table is deliberately small and illustrative. Each rule carries a note that it must be verified against an authoritative source. This is a demonstration, not a clinical decision-support system.

## Security

- **No secrets in the repository.** The API key is read from a `.env` file that is git-ignored. `.env.example` contains placeholders only.
- **Safe uploads.** Allow-listed file types, a size limit of 2 MB per file and 8 MB per request, at most 6 files, content checks (real PNG or JPEG images, plain UTF-8 text), sanitised file names, and no uploads stored on disk or cached.
- **Path traversal blocked.** The web app accepts only file names from its own sample list.
- **Security headers.** Content-Security-Policy (no inline scripts), `X-Content-Type-Options`, `Referrer-Policy` and `Cache-Control: no-store`.
- **Short-lived review data.** Pending reviews live in memory only, under a random token, expire after 30 minutes, and can be used once.
- **Consent.** In live mode, uploading requires confirming that the files contain no real patient information, because the files are sent to Gemini.
- **No real data.** All samples are invented.

## Accessibility

- Skip link, one `h1` per page, landmarks, and `lang` set on the page.
- Every form control has a visible label. Error messages receive focus and use `role="alert"`.
- Tables use header cells with `scope`, and each table has a caption.
- Priority is shown in words, never by colour alone.
- Visible focus outlines, responsive layout, and automatic light and dark themes (`prefers-color-scheme`).
- A print stylesheet gives a clean one-page printout.
- Automated tests check the structure of the three main pages.

## Efficiency and reliability

- Retries with exponential backoff and jitter on 429, 500, 503 and 504, with a 60-second timeout.
- Optional fallback models (`GEMINI_FALLBACK_MODELS`) are tried when a model is overloaded or out of quota.
- Successful extractions are cached locally by file hash, so the same document is never sent twice.
- A short delay between files in batch runs keeps usage within free-tier limits.
- **Demo mode** (`DEMO_MODE=1`) returns saved answers for three sample documents, so the whole app can be run and tested without an API key or quota.

## Project structure

```
app/
  extractor.py    Gemini extraction, retries, fallback, cache, demo mode
  models.py       Pydantic schema (facts, confidence, provenance)
  merge.py        merging documents and conflict detection
  rules.py        lookup tables (blood thinners, interactions, brand names)
  flags.py        critical flags and interaction checks
  summary.py      builds the one-page ER summary
  review.py       the "check these facts" step
  uploads.py      safe upload validation
  web.py          Flask routes and security headers
  templates/      HTML pages
  static/         CSS and one small script
scripts/          sample generator, key check, extraction runner
samples/          invented documents (and expected answers for three)
tests/            automated tests
```

## Setup and run

Requires Python 3.11 or newer.

```bash
git clone https://github.com/Swativerma082/medical-history-organizer.git
cd medical-history-organizer
python -m venv .venv
```

Activate the environment: on Windows PowerShell `.venv\Scripts\Activate.ps1`, on macOS or Linux `source .venv/bin/activate`. Then:

```bash
pip install -r requirements.txt
pytest -v
```

The tests need no API key. To run the app without a key, in demo mode:

```bash
# Windows PowerShell
$env:DEMO_MODE = "1"
flask --app app.web run
```

On macOS or Linux, use `DEMO_MODE=1 flask --app app.web run`. Then open http://127.0.0.1:5000 and choose sample document 02, 03 or 12 (the three with saved demo answers).

### Live mode (real Gemini calls)

1. Copy `.env.example` to `.env` and fill in the values.
2. Set `DEMO_MODE=0`.
3. Check your setup with `python scripts/check_key.py`.
4. Start the app the same way as above.

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | your key from Google AI Studio (never commit it) |
| `GEMINI_MODEL` | a Gemini text and vision model, for example `gemini-3.5-flash-lite` |
| `GEMINI_FALLBACK_MODELS` | optional, comma-separated backups |
| `DEMO_MODE` | `1` to use saved answers, `0` for live calls |

Model names and free-tier limits change often, so choose a current model from Google AI Studio. Image-generation models do not work here.

## Testing

72 automated tests cover the data models, merging and conflict handling, flags and interaction rules, duplicate-therapy warnings, the review step, upload validation, the web routes (including path traversal and security headers), the extractor (using a fake client, so tests never call the real API), and page accessibility structure.

```bash
pytest -v
```

## Assumptions

- Documents are in English and the data is invented. No real patient information should be used.
- All medicines listed in a record are treated as current, because the schema has no stop date.
- A single user runs the app locally. Review state is held in memory and is not shared between servers.
- Gemini's free tier is enough for a demo; heavy use needs a paid plan.
- The interaction table is a small demonstration and needs clinical verification before real use.

## Limitations

- Handwriting and poor scans are read on a best-effort basis. Low-confidence results are flagged, not trusted.
- The rule tables are small and English-only.
- There are no user accounts, no database, and no deployment configuration.
- In demo mode, only three documents have saved answers.

## Disclaimer

This software supports, and does not replace, a clinician's judgment. It is not medical advice, not a diagnostic tool, and has not been clinically validated. Always confirm information with the original records and a qualified professional.

## Built with

Python, Flask, Pydantic, the Google Gemini API (`google-genai`), and pytest. Built with Google Antigravity.
