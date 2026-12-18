# Lab Manager (prototype)

A simple web app for laboratory staff (technicians and administrators).
Patients do not log in. Built step by step so you can learn from it.

**Stack:** React + TypeScript (frontend), Python + FastAPI + SQLAlchemy (backend), SQLite (database).

## Project structure

```
lab-management/
├── backend/
│   ├── requirements.txt        Python packages to install
│   └── app/
│       ├── main.py             Starts the API, creates tables on startup
│       ├── database.py         Database connection (change DATABASE_URL for PostgreSQL later)
│       ├── models.py           Database tables: patients, tests, orders
│       ├── schemas.py          Shapes of data sent to the frontend
│       ├── seed.py             Fills the database with dummy data
│       └── routers/
│           └── dashboard.py    GET /api/dashboard/stats
└── frontend/
    ├── package.json            JavaScript packages and scripts
    ├── vite.config.ts          Dev server; forwards /api to the backend
    ├── index.html              The single HTML page React renders into
    └── src/
        ├── main.tsx            Starts React
        ├── App.tsx             Root component
        ├── types.ts            TypeScript types for API data
        ├── styles.css          All styling
        ├── api/client.ts       All backend calls live here
        ├── components/
        │   ├── Layout.tsx      Sidebar + page frame
        │   └── StatCard.tsx    One dashboard number card
        └── pages/
            └── Dashboard.tsx   The dashboard page
```

## How to run

You need Python 3.10+ and Node.js 18+. Open two terminals.

### Terminal 1: backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.seed                 # creates lab.db with dummy data
uvicorn app.main:app --reload
```

The API runs at http://localhost:8000. Interactive docs: http://localhost:8000/docs

### Terminal 2: frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 to see the dashboard.

## What the dashboard numbers mean

- **Total Patients**: all patients in the database.
- **Today's Patients**: patients registered today.
- **Total Tests**: tests in the test catalogue.
- **Pending Reports**: orders that are not yet approved.

## Notes

- All patient data is dummy data. No reference ranges are included; you will add them yourself in the Test Management step.
- To reset the data, stop the backend, delete `backend/lab.db`, and run `python -m app.seed` again.

## Next steps

1. Patient Management
2. Test Management
3. Test Booking
4. Result Entry
5. Report PDF
6. Billing
