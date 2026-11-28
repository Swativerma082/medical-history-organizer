"""Small, illustrative lookup tables for safety checks.

These tables are a demonstration, NOT a clinical decision-support system.
Every interaction rule must be verified against an authoritative source
(for example a drug label or MedlinePlus) before final submission.
"""

VERIFY_NOTE = "TO VERIFY against an authoritative source before final submission"

# Blood thinners (bleeding risk matters in any emergency).
ANTICOAGULANTS = {"warfarin", "apixaban", "rivaroxaban", "dabigatran", "heparin"}
ANTIPLATELETS = {"aspirin", "clopidogrel", "prasugrel", "ticagrelor"}

# Common brand names mapped to generic names (lowercase).
BRAND_TO_GENERIC = {
    "coumadin": "warfarin",
    "eliquis": "apixaban",
    "xarelto": "rivaroxaban",
    "pradaxa": "dabigatran",
    "plavix": "clopidogrel",
    "brilinta": "ticagrelor",
    "ecosprin": "aspirin",
    "disprin": "aspirin",
    "brufen": "ibuprofen",
    "advil": "ibuprofen",
    "prilosec": "omeprazole",
    "omez": "omeprazole",
    "augmentin": "amoxicillin-clavulanate",
}

# Words in a procedure or condition name that suggest an implanted device.
IMPLANT_KEYWORDS = ("stent", "pacemaker", "defibrillator", "prosthetic valve", "valve replacement")

# Words in a condition name that suggest diabetes.
DIABETES_KEYWORDS = ("diabetes", "t1dm", "t2dm")

# Each rule describes one possible drug-drug interaction in plain language.
INTERACTION_RULES = [
    {
        "drug_a": "warfarin",
        "drug_b": "aspirin",
        "effect": "May increase the risk of bleeding.",
        "severity": "high",
        "source_note": VERIFY_NOTE,
    },
    {
        "drug_a": "warfarin",
        "drug_b": "ibuprofen",
        "effect": "May increase the risk of bleeding.",
        "severity": "high",
        "source_note": VERIFY_NOTE,
    },
    {
        "drug_a": "clopidogrel",
        "drug_b": "omeprazole",
        "effect": "Omeprazole may reduce how well clopidogrel works.",
        "severity": "moderate",
        "source_note": VERIFY_NOTE,
    },
]

# If a patient is allergic to a key drug, these related drugs are also a concern.
ALLERGY_CLASSES = {
    "penicillin": {
        "penicillin",
        "amoxicillin",
        "ampicillin",
        "amoxicillin-clavulanate",
    },
}

# Every generic drug name the tables above know about (used to spot a drug
# inside a longer name like "Warfarin 5 mg").
KNOWN_GENERICS = (
    set(ANTICOAGULANTS)
    | set(ANTIPLATELETS)
    | {rule["drug_a"] for rule in INTERACTION_RULES}
    | {rule["drug_b"] for rule in INTERACTION_RULES}
    | {drug for members in ALLERGY_CLASSES.values() for drug in members}
)