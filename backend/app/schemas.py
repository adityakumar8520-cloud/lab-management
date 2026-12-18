"""API response shapes (Pydantic schemas).

Models (models.py) describe how data is STORED in the database.
Schemas (this file) describe how data is SENT to / RECEIVED from the frontend.
Keeping them separate lets you change one without breaking the other.
"""

from pydantic import BaseModel


class DashboardStats(BaseModel):
    total_patients: int
    todays_patients: int
    total_tests: int
    pending_reports: int
