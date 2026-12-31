"""Non-destructive diagnostic test catalogue & parameter template bootstrap.

Important: No medical reference intervals are invented here. Standard parameter
names, units, specimen types, and result formats are seeded; biological
reference intervals are left configurable for laboratory professionals.
"""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ReferenceInterval, Test, TestParameter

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


# Default editable template biological reference intervals (standard adult values).
# Laboratories must review & adjust these against their own analyzers, reagent kits, and local populations.
_TEMPLATE_NOTE = (
    "Standard adult template range — verify against your analyzer/reagent kit before clinical use."
)

# parameter_code -> list of dicts (gender, age_min_years, age_max_years, lower_limit, upper_limit,
#                                   critical_low, critical_high, text_interval, notes)
DEFAULT_REFERENCE_INTERVALS: dict[str, list[dict]] = {
    # HAEMATOLOGY / CBC
    "HB": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 13.0, "upper_limit": 17.0, "critical_low": 7.0, "critical_high": 20.0},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 12.0, "upper_limit": 15.5, "critical_low": 7.0, "critical_high": 20.0},
    ],
    "TLC": [{"gender": "Any", "lower_limit": 4000, "upper_limit": 11000, "critical_low": 2000, "critical_high": 30000}],
    "TC": [{"gender": "Any", "lower_limit": 4000, "upper_limit": 11000, "critical_low": 2000, "critical_high": 30000}],
    "NEUT": [{"gender": "Any", "lower_limit": 40, "upper_limit": 75}],
    "LYMPH": [{"gender": "Any", "lower_limit": 20, "upper_limit": 45}],
    "EOS": [{"gender": "Any", "lower_limit": 1, "upper_limit": 6}],
    "MONO": [{"gender": "Any", "lower_limit": 2, "upper_limit": 10}],
    "BASO": [{"gender": "Any", "lower_limit": 0, "upper_limit": 2}],
    "RBC": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 4.5, "upper_limit": 5.9},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 4.0, "upper_limit": 5.2},
    ],
    "HCT": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 40.0, "upper_limit": 54.0},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 36.0, "upper_limit": 48.0},
    ],
    "MCV": [{"gender": "Any", "lower_limit": 80.0, "upper_limit": 100.0}],
    "MCH": [{"gender": "Any", "lower_limit": 27.0, "upper_limit": 32.0}],
    "MCHC": [{"gender": "Any", "lower_limit": 32.0, "upper_limit": 36.0}],
    "RDW_CV": [{"gender": "Any", "lower_limit": 11.5, "upper_limit": 14.5}],
    "RDW_SD": [{"gender": "Any", "lower_limit": 39.0, "upper_limit": 46.0}],
    "PLT": [{"gender": "Any", "lower_limit": 150.0, "upper_limit": 450.0, "critical_low": 50.0, "critical_high": 1000.0}],
    "PCT": [{"gender": "Any", "lower_limit": 0.15, "upper_limit": 0.36}],
    "MPV": [{"gender": "Any", "lower_limit": 7.5, "upper_limit": 11.5}],
    "P_LCR": [{"gender": "Any", "lower_limit": 15.0, "upper_limit": 35.0}],
    "P_LCC": [{"gender": "Any", "lower_limit": 30.0, "upper_limit": 90.0}],
    "ESR": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 0, "upper_limit": 15},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 0, "upper_limit": 20},
    ],
    # BIOCHEMISTRY - BLOOD SUGAR
    "FBS": [{"gender": "Any", "lower_limit": 70, "upper_limit": 100, "critical_low": 50, "critical_high": 400}],
    "PPBS": [{"gender": "Any", "lower_limit": 70, "upper_limit": 140, "critical_low": 50, "critical_high": 400}],
    "RBS": [{"gender": "Any", "lower_limit": 70, "upper_limit": 140, "critical_low": 50, "critical_high": 400}],
    "BS": [{"gender": "Any", "lower_limit": 70, "upper_limit": 140, "critical_low": 50, "critical_high": 400}],
    "HBA1C": [{
        "gender": "Any",
        "lower_limit": 4.0,
        "upper_limit": 5.6,
        "notes": "Normal: <5.7% | Prediabetes: 5.7-6.4% | Diabetes: >=6.5% (template — verify before clinical use).",
    }],
    # BIOCHEMISTRY - LIPID PROFILE
    "CHOL": [{"gender": "Any", "lower_limit": 0, "upper_limit": 200, "text_interval": "Desirable: < 200"}],
    "TGL": [{"gender": "Any", "lower_limit": 0, "upper_limit": 150, "text_interval": "Normal: < 150"}],
    "HDL": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 40, "upper_limit": 100, "text_interval": "> 40"},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 50, "upper_limit": 100, "text_interval": "> 50"},
    ],
    "LDL": [{"gender": "Any", "lower_limit": 0, "upper_limit": 100, "text_interval": "Optimal: < 100"}],
    "VLDL": [{"gender": "Any", "lower_limit": 5, "upper_limit": 30}],
    # BIOCHEMISTRY - LFT
    "TBIL": [{"gender": "Any", "lower_limit": 0.2, "upper_limit": 1.2}],
    "BILI": [{"gender": "Any", "lower_limit": 0.2, "upper_limit": 1.2}],
    "DBIL": [{"gender": "Any", "lower_limit": 0.0, "upper_limit": 0.3}],
    "IBIL": [{"gender": "Any", "lower_limit": 0.2, "upper_limit": 0.9}],
    "SGOT": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 10, "upper_limit": 40},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 10, "upper_limit": 35},
    ],
    "SGPT": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 10, "upper_limit": 45},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 7, "upper_limit": 35},
    ],
    "ALP": [{"gender": "Any", "lower_limit": 44, "upper_limit": 147}],
    "TPROT": [{"gender": "Any", "lower_limit": 6.0, "upper_limit": 8.3}],
    "ALB": [{"gender": "Any", "lower_limit": 3.5, "upper_limit": 5.0}],
    "GLOB": [{"gender": "Any", "lower_limit": 2.0, "upper_limit": 3.5}],
    "AG_RATIO": [{"gender": "Any", "lower_limit": 1.2, "upper_limit": 2.2}],
    # BIOCHEMISTRY - KFT
    "UREA": [{"gender": "Any", "lower_limit": 15, "upper_limit": 45}],
    "BUN": [{"gender": "Any", "lower_limit": 7, "upper_limit": 20}],
    "CREAT": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 0.7, "upper_limit": 1.3},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 0.6, "upper_limit": 1.1},
    ],
    "URIC": [
        {"gender": "Male", "age_min_years": 18, "age_max_years": 120, "lower_limit": 3.5, "upper_limit": 7.2},
        {"gender": "Female", "age_min_years": 18, "age_max_years": 120, "lower_limit": 2.6, "upper_limit": 6.0},
    ],
    # ELECTROLYTES
    "NA": [{"gender": "Any", "lower_limit": 135, "upper_limit": 145, "critical_low": 120, "critical_high": 160}],
    "K": [{"gender": "Any", "lower_limit": 3.5, "upper_limit": 5.1, "critical_low": 2.5, "critical_high": 6.5}],
    "CL": [{"gender": "Any", "lower_limit": 98, "upper_limit": 107}],
    # ENDOCRINOLOGY / THYROID
    "T3": [{"gender": "Any", "lower_limit": 0.8, "upper_limit": 2.0}],
    "T4": [{"gender": "Any", "lower_limit": 5.1, "upper_limit": 14.1}],
    "TSH": [{"gender": "Any", "lower_limit": 0.4, "upper_limit": 4.5}],
    # INFLAMMATION
    "CRP": [{"gender": "Any", "lower_limit": 0, "upper_limit": 6.0}],
    # URINE NUMERICAL
    "SP_GR": [{"gender": "Any", "lower_limit": 1.005, "upper_limit": 1.030}],
    "PH": [{"gender": "Any", "lower_limit": 4.5, "upper_limit": 8.0}],
}


def ensure_default_reference_intervals(db: Session, lab_id: int = 1) -> int:
    """Non-destructively seed standard adult draft reference intervals for parameters that have none."""
    params = db.scalars(
        select(TestParameter).where(TestParameter.lab_id == lab_id)
    ).all()
    today = date.today()
    created = 0

    for param in params:
        templates = DEFAULT_REFERENCE_INTERVALS.get(param.parameter_code.upper())
        if not templates:
            continue
        has_interval = (
            db.scalar(
                select(ReferenceInterval.id)
                .where(ReferenceInterval.parameter_id == param.id)
                .limit(1)
            )
            is not None
        )
        if has_interval:
            continue

        for row in templates:
            db.add(
                ReferenceInterval(
                    lab_id=lab_id,
                    parameter_id=param.id,
                    gender=row.get("gender", "Any"),
                    age_min_years=row.get("age_min_years"),
                    age_max_years=row.get("age_max_years"),
                    sample_type=param.specimen_type,
                    effective_date=today,
                    lower_limit=row.get("lower_limit"),
                    upper_limit=row.get("upper_limit"),
                    critical_low=row.get("critical_low"),
                    critical_high=row.get("critical_high"),
                    text_interval=row.get("text_interval"),
                    notes=row.get("notes", _TEMPLATE_NOTE),
                    is_active=True,
                )
            )
            created += 1

    if created:
        db.commit()
    return created
