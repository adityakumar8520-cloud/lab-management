"""Lightweight schema upgrade & automatic SQLite backup helper."""

import shutil
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, inspect, text

from .database import BACKEND_DIR

BACKUP_DIR = BACKEND_DIR / "backups"

# Table -> list of (column_name, sql_column_definition)
REQUIRED_COLUMNS = {
    "lab_settings": [
        ("city", "VARCHAR(80)"),
        ("state", "VARCHAR(80)"),
        ("pin_code", "VARCHAR(20)"),
        ("default_signatory_qualification", "VARCHAR(120)"),
        ("default_signatory_reg_no", "VARCHAR(100)"),
        ("default_signatory_signature_data_url", "TEXT"),
        ("report_accent_color", "VARCHAR(20) DEFAULT '#0f766e'"),
        ("report_header_style", "VARCHAR(20) DEFAULT 'classic'"),
        ("letterhead_top_margin_mm", "FLOAT DEFAULT 14.0"),
        ("show_qr_code_on_report", "BOOLEAN DEFAULT 1"),
        ("show_specimen_on_report", "BOOLEAN DEFAULT 1"),
        ("public_base_url", "VARCHAR(200)"),
    ],
    "generated_reports": [
        ("share_token", "VARCHAR(64)"),
    ],
    "reference_intervals": [
        ("sample_type", "VARCHAR(80)"),
        ("effective_date", "DATE"),
    ],
    "doctors": [
        ("address", "VARCHAR(255)"),
    ],
    "patients": [
        ("lab_id", "INTEGER DEFAULT 1"),
        ("age_years", "INTEGER"),
        ("email", "VARCHAR(120)"),
        ("doctor_id", "INTEGER"),
        ("referring_doctor", "VARCHAR(120)"),
        ("updated_at", "DATETIME"),
    ],
    "patient_visits": [
        ("lab_id", "INTEGER DEFAULT 1"),
        ("doctor_id", "INTEGER"),
    ],
    "tests": [
        ("lab_id", "INTEGER DEFAULT 1"),
        ("department", "VARCHAR(80) DEFAULT 'OTHER'"),
        ("price", "FLOAT DEFAULT 0.0"),
        ("specimen_type", "VARCHAR(80)"),
        ("report_format", "VARCHAR(40) DEFAULT 'standard'"),
        ("display_order", "INTEGER DEFAULT 100"),
        ("is_active", "BOOLEAN DEFAULT 1"),
        ("created_at", "DATETIME"),
        ("updated_at", "DATETIME"),
    ],
    "orders": [
        ("lab_id", "INTEGER DEFAULT 1"),
        ("visit_id", "INTEGER"),
        ("report_code", "VARCHAR(30)"),
        ("doctor_id", "INTEGER"),
        ("total_amount", "FLOAT DEFAULT 0.0"),
        ("discount_amount", "FLOAT DEFAULT 0.0"),
        ("paid_amount", "FLOAT DEFAULT 0.0"),
        ("payment_status", "VARCHAR(20) DEFAULT 'unpaid'"),
        ("result_entered_at", "DATETIME"),
        ("reviewed_at", "DATETIME"),
        ("approved_at", "DATETIME"),
        ("approved_by_id", "INTEGER"),
    ],
}


def create_sqlite_backup(db_path: Path, reason: str = "manual") -> Path:
    """Create a timestamped copy of a SQLite database file in backend/backups/."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_reason = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in reason)
    dest = BACKUP_DIR / f"lab_{safe_reason}_{timestamp}.db"
    shutil.copy2(db_path, dest)
    return dest


def ensure_schema_columns(engine: Engine) -> None:
    """Add any newly introduced columns to existing tables without losing data."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    missing_items: list[tuple[str, str, str]] = []
    for table_name, columns in REQUIRED_COLUMNS.items():
        if table_name not in existing_tables:
            continue
        present = {col["name"] for col in inspector.get_columns(table_name)}
        for col_name, col_type in columns:
            if col_name not in present:
                missing_items.append((table_name, col_name, col_type))

    if not missing_items:
        return

    db_file = engine.url.database
    if engine.url.drivername.startswith("sqlite") and db_file and db_file != ":memory:":
        db_path = Path(db_file)
        if db_path.exists() and db_path.stat().st_size > 0:
            create_sqlite_backup(db_path, reason="pre_migration")

    with engine.begin() as conn:
        for table_name, col_name, col_type in missing_items:
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))
