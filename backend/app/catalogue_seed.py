"""Non-destructive diagnostic test catalogue & parameter template bootstrap.

Important: No medical reference intervals are invented here. Standard parameter
names, units, specimen types, and result formats are seeded; biological
reference intervals are left configurable for laboratory professionals.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Test, TestParameter

# (code, name, department, price, specimen_type, report_format, display_order)
CATALOGUE_TESTS = [
    # HAEMATOLOGY
    ("CBC", "Complete Blood Count (CBC)", "HAEMATOLOGY", 350.0, "EDTA Whole Blood", "grouped_panel", 10),
    ("TC", "Total Count (TC)", "HAEMATOLOGY", 120.0, "EDTA Whole Blood", "standard", 11),
    ("DC", "Differential Count (DC)", "HAEMATOLOGY", 120.0, "EDTA Whole Blood", "standard", 12),
    ("HB", "Haemoglobin (Hb%)", "HAEMATOLOGY", 100.0, "EDTA Whole Blood", "standard", 13),
    ("ESR", "ESR", "HAEMATOLOGY", 120.0, "EDTA / Citrate Blood", "standard", 14),
    ("PLT", "Platelet Count", "HAEMATOLOGY", 150.0, "EDTA Whole Blood", "standard", 15),

    # BIOCHEMISTRY
    ("FBS", "Fasting Blood Sugar (FBS)", "BIOCHEMISTRY", 90.0, "Fluoride Plasma (Fasting)", "standard", 20),
    ("PPBS", "Postprandial Blood Sugar (PPBS)", "BIOCHEMISTRY", 90.0, "Fluoride Plasma (PP)", "standard", 21),
    ("RBS", "Random Blood Sugar (RBS)", "BIOCHEMISTRY", 90.0, "Fluoride Plasma", "standard", 22),
    ("BS", "Blood Sugar", "BIOCHEMISTRY", 80.0, "Fluoride Plasma", "standard", 23),
    ("HBA1C", "HbA1c", "BIOCHEMISTRY", 450.0, "EDTA Whole Blood", "standard", 24),
    ("CHOL", "Total Cholesterol", "BIOCHEMISTRY", 180.0, "Serum", "standard", 25),
    ("TGL", "Triglycerides (TGL)", "BIOCHEMISTRY", 200.0, "Serum", "standard", 26),
    ("HDL", "HDL Cholesterol", "BIOCHEMISTRY", 220.0, "Serum", "standard", 27),
    ("SGPT", "SGPT (ALT)", "BIOCHEMISTRY", 180.0, "Serum", "standard", 28),
    ("SGOT", "SGOT (AST)", "BIOCHEMISTRY", 180.0, "Serum", "standard", 29),
    ("BILI", "Bilirubin (Total & Direct)", "BIOCHEMISTRY", 200.0, "Serum", "standard", 30),
    ("CREAT", "Serum Creatinine", "BIOCHEMISTRY", 180.0, "Serum", "standard", 31),
    ("UREA", "Blood Urea", "BIOCHEMISTRY", 180.0, "Serum", "standard", 32),
    ("URIC", "Serum Uric Acid", "BIOCHEMISTRY", 200.0, "Serum", "standard", 33),
    ("LIPID", "Lipid Profile", "BIOCHEMISTRY", 550.0, "Serum (Fasting)", "standard", 34),
    ("ELEC", "Electrolytes (Na, K, Cl)", "BIOCHEMISTRY", 450.0, "Serum", "standard", 35),
    ("LFT", "Liver Function Test (LFT)", "BIOCHEMISTRY", 650.0, "Serum", "standard", 36),
    ("KFT", "Kidney Function Test (KFT)", "BIOCHEMISTRY", 650.0, "Serum", "standard", 37),

    # SEROLOGY / IMMUNOLOGY
    ("WIDAL", "Widal Test", "SEROLOGY / IMMUNOLOGY", 250.0, "Serum", "widal_matrix", 40),
    ("CRP", "C-Reactive Protein (CRP)", "SEROLOGY / IMMUNOLOGY", 350.0, "Serum", "standard", 41),
    ("RA", "RA Factor", "SEROLOGY / IMMUNOLOGY", 350.0, "Serum", "standard", 42),
    ("ASO", "ASO Titre", "SEROLOGY / IMMUNOLOGY", 350.0, "Serum", "standard", 43),
    ("VDRL", "VDRL", "SEROLOGY / IMMUNOLOGY", 250.0, "Serum", "standard", 44),
    ("HIV", "HIV I & II", "SEROLOGY / IMMUNOLOGY", 400.0, "Serum", "standard", 45),
    ("HBSAG", "HBsAg", "SEROLOGY / IMMUNOLOGY", 350.0, "Serum", "standard", 46),
    ("HCV", "Anti-HCV", "SEROLOGY / IMMUNOLOGY", 500.0, "Serum", "standard", 47),

    # ENDOCRINOLOGY
    ("T3", "Triiodothyronine (T3)", "ENDOCRINOLOGY", 250.0, "Serum", "standard", 50),
    ("T4", "Thyroxine (T4)", "ENDOCRINOLOGY", 250.0, "Serum", "standard", 51),
    ("TSH", "Thyroid Stimulating Hormone (TSH)", "ENDOCRINOLOGY", 350.0, "Serum", "standard", 52),

    # CLINICAL PATHOLOGY / MICROBIOLOGY
    ("URINE", "Urine R/M", "CLINICAL PATHOLOGY / MICROBIOLOGY", 150.0, "Urine", "grouped_panel", 60),
    ("URINE_CS", "Urine C/S", "CLINICAL PATHOLOGY / MICROBIOLOGY", 550.0, "Midstream Urine", "grouped_panel", 61),
    ("STOOL_RM", "Stool R/M", "CLINICAL PATHOLOGY / MICROBIOLOGY", 150.0, "Stool", "grouped_panel", 62),
    ("STOOL_CS", "Stool C/S", "CLINICAL PATHOLOGY / MICROBIOLOGY", 550.0, "Stool", "grouped_panel", 63),
    ("MP", "Malaria Parasite (MP)", "CLINICAL PATHOLOGY / MICROBIOLOGY", 200.0, "EDTA Whole Blood", "standard", 64),
]

# test_code -> list of (param_code, param_name, group_name, result_type, unit)
TEST_PARAMETER_TEMPLATES: dict[str, list[tuple[str, str, str | None, str, str | None]]] = {
    "CBC": [
        ("HB", "Haemoglobin (Hb)", None, "numerical", "g/dL"),
        ("TLC", "Total Leucocytes Count (TLC)", None, "numerical", "/cumm"),
        ("NEUT", "Neutrophils", "DIFFERENTIAL LEUCOCYTE COUNT (DLC)", "numerical", "%"),
        ("LYMPH", "Lymphocytes", "DIFFERENTIAL LEUCOCYTE COUNT (DLC)", "numerical", "%"),
        ("EOS", "Eosinophils", "DIFFERENTIAL LEUCOCYTE COUNT (DLC)", "numerical", "%"),
        ("MONO", "Monocytes", "DIFFERENTIAL LEUCOCYTE COUNT (DLC)", "numerical", "%"),
        ("BASO", "Basophils", "DIFFERENTIAL LEUCOCYTE COUNT (DLC)", "numerical", "%"),
        ("RBC", "Red Blood Cells (RBC)", None, "numerical", "million/cumm"),
        ("HCT", "PCV / HCT", None, "numerical", "%"),
        ("MCV", "Mean Corpuscular Volume (MCV)", None, "numerical", "fL"),
        ("MCH", "Mean Corpuscular Hemoglobin (MCH)", None, "numerical", "pg"),
        ("MCHC", "MCHC", None, "numerical", "g/dL"),
        ("RDW_CV", "RDW-CV", None, "numerical", "%"),
        ("RDW_SD", "RDW-SD", None, "numerical", "fL"),
        ("PLT", "Platelet Count (PLT)", None, "numerical", "thou/mm3"),
        ("PCT", "PCT", None, "numerical", "%"),
        ("MPV", "MPV", None, "numerical", "fL"),
        ("P_LCR", "P-LCR", None, "numerical", "%"),
        ("P_LCC", "P-LCC", None, "numerical", "10^9/L"),
    ],
    "LIPID": [
        ("CHOL", "Total Cholesterol", None, "numerical", "mg/dL"),
        ("TGL", "Triglycerides", None, "numerical", "mg/dL"),
        ("HDL", "HDL Cholesterol", None, "numerical", "mg/dL"),
        ("LDL", "LDL Cholesterol (Calculated)", None, "numerical", "mg/dL"),
        ("VLDL", "VLDL Cholesterol (Calculated)", None, "numerical", "mg/dL"),
    ],
    "LFT": [
        ("TBIL", "Total Bilirubin", None, "numerical", "mg/dL"),
        ("DBIL", "Direct Bilirubin", None, "numerical", "mg/dL"),
        ("IBIL", "Indirect Bilirubin", None, "numerical", "mg/dL"),
        ("SGOT", "SGOT / AST", None, "numerical", "U/L"),
        ("SGPT", "SGPT / ALT", None, "numerical", "U/L"),
        ("ALP", "Alkaline Phosphatase", None, "numerical", "U/L"),
        ("TPROT", "Total Protein", None, "numerical", "g/dL"),
        ("ALB", "Albumin", None, "numerical", "g/dL"),
        ("GLOB", "Globulin", None, "numerical", "g/dL"),
        ("AG_RATIO", "A/G Ratio", None, "numerical", "Ratio"),
    ],
    "KFT": [
        ("UREA", "Urea", None, "numerical", "mg/dL"),
        ("BUN", "Blood Urea Nitrogen (BUN)", None, "numerical", "mg/dL"),
        ("CREAT", "Creatinine", None, "numerical", "mg/dL"),
        ("URIC", "Uric Acid", None, "numerical", "mg/dL"),
    ],
    "ELEC": [
        ("NA", "Sodium (Na+)", None, "numerical", "mEq/L"),
        ("K", "Potassium (K+)", None, "numerical", "mEq/L"),
        ("CL", "Chloride (Cl-)", None, "numerical", "mEq/L"),
    ],
    "WIDAL": [
        ("TYPHI_O", "Salmonella Typhi 'O'", "ANTIGEN TITRE (1:20, 1:40, 1:80, 1:160, 1:320)", "titre", "Titre"),
        ("TYPHI_H", "Salmonella Typhi 'H'", "ANTIGEN TITRE (1:20, 1:40, 1:80, 1:160, 1:320)", "titre", "Titre"),
        ("PARA_AH", "Salmonella Paratyphi 'AH'", "ANTIGEN TITRE (1:20, 1:40, 1:80, 1:160, 1:320)", "titre", "Titre"),
        ("PARA_BH", "Salmonella Paratyphi 'BH'", "ANTIGEN TITRE (1:20, 1:40, 1:80, 1:160, 1:320)", "titre", "Titre"),
    ],
    "URINE": [
        ("COLOUR", "Colour", "PHYSICAL EXAMINATION", "qualitative", None),
        ("APPEAR", "Appearance", "PHYSICAL EXAMINATION", "qualitative", None),
        ("SP_GR", "Specific Gravity", "PHYSICAL EXAMINATION", "numerical", None),
        ("PH", "pH", "CHEMICAL EXAMINATION", "numerical", None),
        ("SUGAR", "Urine Sugar", "CHEMICAL EXAMINATION", "semi_quantitative", None),
        ("PROTEIN", "Urine Protein", "CHEMICAL EXAMINATION", "semi_quantitative", None),
        ("PUS_CELLS", "Pus Cells", "MICROSCOPIC EXAMINATION", "qualitative", "/hpf"),
        ("RBC_URINE", "Red Blood Cells", "MICROSCOPIC EXAMINATION", "qualitative", "/hpf"),
        ("EPITHELIAL", "Epithelial Cells", "MICROSCOPIC EXAMINATION", "qualitative", "/hpf"),
    ],
    "URINE_CS": [
        ("ORGANISM", "Organism Isolated", "CULTURE AND SENSITIVITY", "qualitative", None),
        ("COLONY_CNT", "Colony Count", "CULTURE AND SENSITIVITY", "qualitative", "CFU/mL"),
        ("SENSITIVITY", "Antibiotic Sensitivity", "CULTURE AND SENSITIVITY", "qualitative", None),
    ],
    "STOOL_RM": [
        ("COLOUR", "Colour", "PHYSICAL EXAMINATION", "qualitative", None),
        ("CONSIST", "Consistency", "PHYSICAL EXAMINATION", "qualitative", None),
        ("OCCULT", "Occult Blood", "CHEMICAL EXAMINATION", "qualitative", None),
        ("OVA_CYST", "Ova / Cysts", "MICROSCOPIC EXAMINATION", "qualitative", None),
    ],
    "STOOL_CS": [
        ("ORGANISM", "Organism Isolated", "CULTURE AND SENSITIVITY", "qualitative", None),
        ("SENSITIVITY", "Antibiotic Sensitivity", "CULTURE AND SENSITIVITY", "qualitative", None),
    ],
}

SINGLE_PARAM_UNITS: dict[str, tuple[str, str | None]] = {
    "TC": ("numerical", "/cumm"),
    "DC": ("qualitative", "%"),
    "HB": ("numerical", "g/dL"),
    "ESR": ("numerical", "mm/1st hr"),
    "PLT": ("numerical", "thou/mm3"),
    "FBS": ("numerical", "mg/dL"),
    "PPBS": ("numerical", "mg/dL"),
    "RBS": ("numerical", "mg/dL"),
    "BS": ("numerical", "mg/dL"),
    "HBA1C": ("numerical", "%"),
    "CHOL": ("numerical", "mg/dL"),
    "TGL": ("numerical", "mg/dL"),
    "HDL": ("numerical", "mg/dL"),
    "SGPT": ("numerical", "U/L"),
    "SGOT": ("numerical", "U/L"),
    "BILI": ("numerical", "mg/dL"),
    "CREAT": ("numerical", "mg/dL"),
    "UREA": ("numerical", "mg/dL"),
    "URIC": ("numerical", "mg/dL"),
    "CRP": ("numerical", "mg/L"),
    "RA": ("semi_quantitative", "IU/mL"),
    "ASO": ("semi_quantitative", "IU/mL"),
    "VDRL": ("qualitative", None),
    "HIV": ("qualitative", None),
    "HBSAG": ("qualitative", None),
    "HCV": ("qualitative", None),
    "T3": ("numerical", "ng/mL"),
    "T4": ("numerical", "ug/dL"),
    "TSH": ("numerical", "uIU/mL"),
    "MP": ("qualitative", None),
}


def ensure_test_catalogue(db: Session, lab_id: int = 1) -> None:
    """Safely upgrade existing tests and seed missing department tests & parameters."""
    existing_by_code = {
        t.code.upper(): t
        for t in db.scalars(select(Test).where(Test.lab_id == lab_id)).all()
    }
    now = datetime.now()

    for code, name, department, price, specimen, report_format, order in CATALOGUE_TESTS:
        existing = existing_by_code.get(code.upper())
        if existing is None:
            test = Test(
                lab_id=lab_id,
                code=code,
                name=name,
                category=department,
                department=department,
                price=price,
                specimen_type=specimen,
                report_format=report_format,
                display_order=order,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            db.add(test)
            db.flush()
            existing_by_code[code.upper()] = test
        else:
            # Preserve custom edits, only backfill missing Stage 2 fields on legacy rows.
            if not existing.department or existing.department == "OTHER":
                existing.department = department
            if not existing.category:
                existing.category = department
            if existing.price is None or existing.price == 0.0:
                existing.price = price
            if not existing.specimen_type:
                existing.specimen_type = specimen
            if not existing.report_format:
                existing.report_format = report_format
            if existing.display_order is None or existing.display_order == 100:
                existing.display_order = order
            if existing.is_active is None:
                existing.is_active = True

    db.flush()

    # Ensure parameter templates exist for any test that currently has 0 parameters.
    for code, test in existing_by_code.items():
        has_params = (
            db.scalar(
                select(TestParameter.id).where(TestParameter.test_id == test.id).limit(1)
            )
            is not None
        )
        if has_params:
            continue

        if code in TEST_PARAMETER_TEMPLATES:
            for idx, (p_code, p_name, group_name, r_type, unit) in enumerate(
                TEST_PARAMETER_TEMPLATES[code], start=1
            ):
                db.add(
                    TestParameter(
                        lab_id=lab_id,
                        test_id=test.id,
                        parameter_code=p_code,
                        parameter_name=p_name,
                        group_name=group_name,
                        display_order=idx,
                        result_type=r_type,
                        unit=unit,
                        specimen_type=test.specimen_type,
                        is_enabled=True,
                    )
                )
        elif code in SINGLE_PARAM_UNITS:
            r_type, unit = SINGLE_PARAM_UNITS[code]
            db.add(
                TestParameter(
                    lab_id=lab_id,
                    test_id=test.id,
                    parameter_code=code,
                    parameter_name=test.name,
                    display_order=1,
                    result_type=r_type,
                    unit=unit,
                    specimen_type=test.specimen_type,
                    is_enabled=True,
                )
            )

    db.commit()
