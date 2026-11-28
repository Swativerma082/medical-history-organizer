# Virtual Environment Setup (Day 1)

Run these commands from the `medical-history-organizer` project root:

## 1. Create the virtual environment

```powershell
python -m venv .venv
```

## 2. Activate it

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
source .venv/bin/activate
```

## 3. Install dependencies

```powershell
pip install -r requirements.txt
```

## 4. Generate the 12 fake sample documents

```powershell
python scripts/generate_samples.py
```

## 5. Run the schema tests

```powershell
pytest -v
```
