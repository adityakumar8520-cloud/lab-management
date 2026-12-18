"""Fill the database with DUMMY data so the dashboard has something to show.

Run it once from the backend folder:   python -m app.seed

All names and phone numbers below are made up. Test names are real test types,
but no reference ranges are included: you will enter those yourself in the
Test Management step, from your lab's own validated sources.
"""

from datetime import date, datetime, timedelta

from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import Order, Patient, Test

DUMMY_PATIENTS = [
    # (full_name, date_of_birth, gender, phone, days_ago_registered)
    ("Aarav Sharma", date(1990, 4, 12), "Male", "9000000001", 0),
    ("Priya Verma", date(1985, 9, 3), "Female", "9000000002", 0),
    ("Rohan Mehta", date(2001, 1, 25), "Male", "9000000003", 0),
    ("Sneha Patil", date(1978, 11, 30), "Female", "9000000004", 1),
    ("Imran Khan", date(1969, 6, 18), "Male", "9000000005", 1),
    ("Anita Joshi", date(1995, 2, 7), "Female", "9000000006", 2),
    ("Vikram Singh", date(1982, 8, 21), "Male", "9000000007", 3),
    ("Kavita Rao", date(1974, 12, 9), "Female", "9000000008", 5),
    ("Suresh Nair", date(1958, 3, 14), "Male", "9000000009", 7),
    ("Meera Iyer", date(1999, 7, 29), "Female", "9000000010", 10),
    ("Deepak Yadav", date(1988, 10, 5), "Male", "9000000011", 14),
    ("Fatima Sheikh", date(1992, 5, 16), "Female", "9000000012", 20),
]

DUMMY_TESTS = [
    # (code, name, category)
    ("CBC", "Complete Blood Count", "Hematology"),
    ("BS", "Blood Sugar", "Biochemistry"),
    ("WIDAL", "Widal Test", "Serology"),
    ("TSH", "Thyroid Stimulating Hormone", "Endocrinology"),
    ("HBA1C", "HbA1c", "Biochemistry"),
    ("LIPID", "Lipid Profile", "Biochemistry"),
    ("URINE", "Urine Routine", "Clinical Pathology"),
]

# Status of each dummy order, in order. Anything other than "approved" counts as pending.
DUMMY_ORDER_STATUSES = [
    "booked", "booked", "draft", "draft", "reviewed", "approved", "approved", "approved",
]


def seed() -> None:
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        if db.scalar(select(Patient.id).limit(1)) is not None:
            print("Database already has data. Skipping seed.")
            return

        now = datetime.now()

        patients = []
        for index, (name, dob, gender, phone, days_ago) in enumerate(DUMMY_PATIENTS, start=1):
            patients.append(
                Patient(
                    patient_code=f"P-{index:04d}",
                    full_name=name,
                    date_of_birth=dob,
                    gender=gender,
                    phone=phone,
                    address="Dummy address",
                    created_at=now - timedelta(days=days_ago),
                )
            )
        db.add_all(patients)

        db.add_all([Test(code=c, name=n, category=cat) for c, n, cat in DUMMY_TESTS])

        for index, status in enumerate(DUMMY_ORDER_STATUSES, start=1):
            db.add(
                Order(
                    order_code=f"ORD-{index:04d}",
                    patient=patients[index - 1],
                    status=status,
                    created_at=patients[index - 1].created_at,
                )
            )

        db.commit()
        print(
            f"Seeded {len(DUMMY_PATIENTS)} patients, {len(DUMMY_TESTS)} tests, "
            f"{len(DUMMY_ORDER_STATUSES)} orders."
        )


if __name__ == "__main__":
    seed()
