"""Generate 12 fake sample medical documents for one invented patient.

Patient (100% fictional):
    Arthur Pendelton, 74-year-old male
    Conditions: Type 2 Diabetes Mellitus, Coronary Artery Disease, Hypertension
    Procedure: Drug-eluting coronary stent (LAD)
    Blood thinners: Clopidogrel 75 mg + Aspirin 81 mg
    Allergy: Penicillin (severe / anaphylaxis)

Hospitals, clinics, pharmacies, and clinicians below are completely invented.
Run from the project root:
    python scripts/generate_samples.py
"""

from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
MAX_IMAGE_BYTES = 100 * 1024  # 100 KB limit per image


def _write_text(filename: str, content: str) -> Path:
    """Write a UTF-8 sample text document into samples/."""
    path = SAMPLES_DIR / filename
    path.write_text(content.strip() + "\n", encoding="utf-8")
    return path


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    """Load a readable monospace/sans font, falling back safely if needed."""
    for font_name in ("consola.ttf", "cour.ttf", "arial.ttf", "DejaVuSansMono.ttf"):
        try:
            return ImageFont.truetype(font_name, size=size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _render_document_image(
    filename: str,
    lines: Iterable[str],
    *,
    blur_and_rotate: bool = False,
) -> Path:
    """Render plain text lines onto a compact paper-like image under 100 KB."""
    bg_color = (248, 246, 238)
    ink_color = (28, 32, 38)
    width, height = 820, 560

    image = Image.new("RGB", (width, height), color=bg_color)
    draw = ImageDraw.Draw(image)
    header_font = _load_font(20)
    body_font = _load_font(16)

    # Subtle page border so it looks like a scanned form.
    draw.rectangle((18, 18, width - 19, height - 19), outline=(180, 178, 170), width=2)

    y = 38
    for index, line in enumerate(lines):
        font = header_font if index == 0 else body_font
        draw.text((38, y), line, fill=ink_color, font=font)
        y += 34 if index == 0 else 26

    if blur_and_rotate:
        # Simulate an angled, slightly out-of-focus phone snapshot.
        image = image.rotate(3.5, expand=True, fillcolor=bg_color)
        image = image.filter(ImageFilter.GaussianBlur(radius=1.6))

    path = SAMPLES_DIR / filename
    # Convert to grayscale ("L") to keep PNG file sizes well under 100 KB.
    image.convert("L").save(path, format="PNG", optimize=True)
    return path


def generate_typed_text_documents() -> list[Path]:
    """Create 4 clean, typed-style medical text files."""
    files: list[Path] = []

    files.append(
        _write_text(
            "01_prescription.txt",
            """
OAKRIDGE COMMUNITY PHARMACY - PRESCRIPTION RECORD
Date Issued: 2026-10-05
Patient: Arthur Pendelton | Age: 74 | Sex: M
Prescriber: Dr. Thomas Albright, MD (Maplebrook Primary Care)

ALLERGIES ON FILE: Penicillin (Severe - hives and facial swelling)

1. Metformin HCl 500 mg Tablet
   Sig: Take 1 tablet by mouth twice daily with meals.
   Start Date: 2021-03-15 | Refills: 3

2. Clopidogrel 75 mg Tablet (Blood Thinner)
   Sig: Take 1 tablet by mouth once daily. Do not stop without cardiology approval.
   Start Date: 2023-06-14 | Prescriber: Dr. Priya Nair, MD | Refills: 5

3. Aspirin 81 mg Enteric-Coated Tablet
   Sig: Take 1 tablet by mouth once daily.
   Start Date: 2023-06-14 | Prescriber: Dr. Priya Nair, MD
            """,
        )
    )

    files.append(
        _write_text(
            "02_lab_report.txt",
            """
PINECREST DIAGNOSTIC LABS - FINAL REPORT
Collection Date: 2026-10-12
Patient: Arthur Pendelton | Age: 74 | Sex: M
Ordering Physician: Dr. Thomas Albright, MD

RESULTS:
- HbA1c: 7.8 % (Ref: 4.0-5.6) [HIGH]
- Fasting Glucose: 154 mg/dL (Ref: 70-99) [HIGH]
- Serum Creatinine: 1.1 mg/dL (Ref: 0.7-1.3) [NORMAL]
- Platelets: 215 10^3/uL (Ref: 150-400) [NORMAL]
- LDL Cholesterol: 88 mg/dL (Ref: <100) [NORMAL]

Lab Director: Dr. Samuel Okafor, MD
            """,
        )
    )

    files.append(
        _write_text(
            "03_discharge_summary.txt",
            """
MAPLEBROOK GENERAL HOSPITAL - DISCHARGE SUMMARY
Discharge Date: 2023-06-17
Patient: Arthur Pendelton | Age: 74 | Sex: M
Attending Cardiologist: Dr. Priya Nair, MD

PRIMARY DIAGNOSES:
- Coronary Artery Disease (Active, diagnosed 2023-06-14)
- Type 2 Diabetes Mellitus (Active, diagnosed 2016-04-10)
- Hypertension (Active)

HOSPITAL PROCEDURE:
- Drug-eluting coronary stent placement (LAD) on 2023-06-14.
  Notes: Uncomplicated percutaneous coronary intervention at Maplebrook General Hospital.

DISCHARGE MEDICATIONS:
- Clopidogrel 75 mg once daily (Start: 2023-06-14, Prescriber: Dr. Priya Nair)
- Aspirin 81 mg once daily (Start: 2023-06-14, Prescriber: Dr. Priya Nair)
- Metformin 500 mg twice daily (continue home regimen)

ALLERGIES:
- Penicillin: Anaphylaxis (facial swelling and hives) - SEVERE. Avoid all penicillins.

CRITICAL ALERTS:
- On Blood Thinner (Dual Antiplatelet Therapy): Clopidogrel 75 mg + Aspirin 81 mg daily.
            """,
        )
    )

    files.append(
        _write_text(
            "04_clinic_note.txt",
            """
CEDAR VALLEY HEART CLINIC - OUTPATIENT FOLLOW-UP
Visit Date: 2026-10-18
Patient: Arthur Pendelton | Age: 74 | Sex: M
Provider: Dr. Priya Nair, MD

SUBJECTIVE:
Mr. Pendelton returns for routine cardiology checkup. Reports mild bruising on
forearms from blood thinner, no chest pain or shortness of breath. Continues
Metformin 500 mg twice daily for Type 2 Diabetes and Clopidogrel 75 mg daily
plus Aspirin 81 mg daily following his June 2023 LAD heart stent.

ALLERGY CHECK:
Penicillin allergy confirmed (severe facial swelling).

PLAN:
Continue current cardiac regimen. Follow up with primary care for HbA1c of 7.8%.
            """,
        )
    )

    return files


def generate_image_documents() -> list[Path]:
    """Create 3 Pillow images: prescription, lab report, and blurry rotated note."""
    files: list[Path] = []

    files.append(
        _render_document_image(
            "05_prescription_image.png",
            [
                "CEDAR VALLEY HEART CLINIC - RX COPY",
                "--------------------------------------------------",
                "Patient: Arthur Pendelton (Age 74, Male)",
                "Date: 2026-09-20",
                "",
                "Rx 1: Clopidogrel 75 mg",
                "      Take ONE tablet by mouth DAILY (blood thinner)",
                "",
                "Rx 2: Metformin 500 mg",
                "      Take ONE tablet TWICE DAILY with food",
                "",
                "ALLERGY ALERT: PENICILLIN -> SEVERE HIVES / SWELLING",
                "Signed: Dr. Priya Nair, MD",
            ],
        )
    )

    files.append(
        _render_document_image(
            "06_lab_report_image.png",
            [
                "PINECREST DIAGNOSTIC LABS - PRINTED SLIP",
                "--------------------------------------------------",
                "Patient: Arthur Pendelton | Sex: M | Age: 74",
                "Date Collected: 2026-10-12",
                "",
                "HbA1c               7.8 %       (Ref: 4.0-5.6)  HIGH",
                "Fasting Glucose     154 mg/dL   (Ref: 70-99)    HIGH",
                "Creatinine          1.1 mg/dL   (Ref: 0.7-1.3)  OK",
                "Platelets           215 K/uL    (Ref: 150-400)  OK",
                "",
                "Note: Fasting sample confirmed.",
            ],
        )
    )

    files.append(
        _render_document_image(
            "07_blurry_rotated_note.png",
            [
                "MEADOWLARK URGENT CARE - QUICK CARD",
                "--------------------------------------------------",
                "Name: Arthur Pendelton   Age: 74M",
                "PMH: T2DM, LAD Heart Stent (2023)",
                "Blood Thinner: Clopidogrel 75 mg daily",
                "Diabetes Med: Metformin 500 mg BID",
                "ALLERGY: PENICILLIN (anaphylaxis!)",
                "Check BP & glucose at next PCP visit.",
            ],
            blur_and_rotate=True,
        )
    )

    return files


def generate_messy_and_edge_case_documents() -> list[Path]:
    """Create 2 abbreviated notes, 1 voice transcript, 1 conflicting-date doc, 1 missing-dose doc."""
    files: list[Path] = []

    # 2 messy notes full of abbreviations
    files.append(
        _write_text(
            "08_messy_er_note.txt",
            """
MEADOWLARK URGENT CARE TRIAGE NOTE - 2026-11-02
74M Arthur Pendelton c/o mild dizziness x2d, no CP/SOB.
PMH: T2DM, HTN, CAD s/p LAD DES (stent 2023).
Meds: clopidogrel 75 qd (blood thinner), ASA 81 qd, metformin 500 bid.
ALL: PCN -> facial swelling / hives (SEVERE).
Vitals: BP 142/84, HR 72, SpO2 98% RA, BG 168 mg/dL.
A/P: Orthostatic hydration, check CBC/BMP, f/u PCP Dr. Albright in 3d.
            """,
        )
    )

    files.append(
        _write_text(
            "09_messy_cardiology_note.txt",
            """
CEDAR VALLEY HEART CLINIC - SHORTHAND NOTE
Pt: A. Pendelton, 74yo M | Date: 2026-08-11
PMH: CAD s/p PCI/stent, T2DM, HTN.
Current Tx: DAPT (clopidogrel 75mg qd + ASA 81mg qd), met 500 bid.
c/o easy bruising on arms; no melena, no epistaxis.
ALL: PCN (anaphylaxis).
Cont DAPT, f/u labs & lipids q6mo. - Dr. P. Nair
            """,
        )
    )

    # 1 voice-note transcript (rambling family description)
    files.append(
        _write_text(
            "10_family_voice_note.txt",
            """
VOICE NOTE TRANSCRIPT (Recorded by daughter, Clara Pendelton, 2026-11-10)
"Hi doctor, sorry if there's background noise, I'm calling about my dad,
Arthur Pendelton, he's 74. I just wanted to make sure the ER has everything
because he forgets half of it. So he has type 2 diabetes—he takes metformin
every morning and night, the 500 milligram ones. Um, and back in June 2023
he had a heart stent put in at Maplebrook General after some chest pain, and
ever since then he's been on that blood thinner pill, clopidogrel, plus a
baby aspirin. Oh, and PLEASE put a huge red note that he is severely allergic
to penicillin! He took it years ago and his whole face swelled up and he got
terrible hives. That's all, thank you!"
            """,
        )
    )

    # 1 document with a CONFLICTING date (paired against 03_discharge_summary.txt)
    files.append(
        _write_text(
            "11_conflicting_referral_note.txt",
            """
MAPLEBROOK PRIMARY CARE - SPECIALIST REFERRAL LETTER
Date: 2026-09-14
Patient: Arthur Pendelton | Age: 74 | Sex: M
From: Dr. Thomas Albright, MD | To: Pinecrest Ophthalmology

REASON FOR REFERRAL: Annual diabetic retinal screening (Type 2 Diabetes).

PAST MEDICAL HISTORY SUMMARY:
- Type 2 Diabetes Mellitus
- Hypertension
- Coronary Artery Disease: Note states patient underwent LAD coronary stent
  placement on 2023-09-02 (CONFLICTS with discharge summary date 2023-06-14).
- Medications: Clopidogrel 75 mg daily, Aspirin 81 mg daily, Metformin 500 mg BID.
- Allergy: Penicillin (severe anaphylaxis).
            """,
        )
    )

    # 1 document with a medicine whose dose is missing
    files.append(
        _write_text(
            "12_missing_dose_med_note.txt",
            """
OAKRIDGE COMMUNITY CLINIC - MEDICATION RECONCILIATION SHEET
Patient: Arthur Pendelton | Age: 74 | Sex: M
Reviewed By: Nurse Hannah Cho, RN

ACTIVE CONDITIONS:
- Type 2 Diabetes Mellitus
- Hypertension

MEDICATIONS REPORTED BY PATIENT:
- Lisinopril: take once daily for blood pressure (DOSE NOT DOCUMENTED - patient unsure of mg strength)
- Clopidogrel 75 mg: once daily (blood thinner)

ALLERGIES:
- Penicillin: Severe hives and throat swelling
            """,
        )
    )

    return files


def main() -> None:
    """Generate all 12 fake documents and verify image sizes stay under 100 KB."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

    generated: list[Path] = []
    generated.extend(generate_typed_text_documents())
    generated.extend(generate_image_documents())
    generated.extend(generate_messy_and_edge_case_documents())

    print(f"Generated {len(generated)} fake sample files in {SAMPLES_DIR}:")
    for path in generated:
        size_kb = path.stat().st_size / 1024
        if path.suffix.lower() == ".png" and path.stat().st_size >= MAX_IMAGE_BYTES:
            raise RuntimeError(f"{path.name} exceeded 100 KB ({size_kb:.1f} KB)")
        print(f"  - {path.name} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
