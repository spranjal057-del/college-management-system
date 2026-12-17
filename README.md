# CampusOS College Management System

## Run locally (PowerShell)

1. Backend: `cd backend`; `python -m venv .venv`; `.venv\Scripts\Activate.ps1`; `python -m pip install -r requirements.txt`; copy `.env.example .env`; `uvicorn app.main:app --reload`.
2. Frontend in another terminal: `cd frontend`; `npm.cmd install`; `npm.cmd run dev`.
3. Open `http://localhost:5173`. API docs are at `http://localhost:8000/docs`.

Demo accounts (change passwords before any shared deployment): admin `admin@campus.edu` / `Admin123!`; teacher `teacher@campus.edu` / `Teacher123!`; student `student@campus.edu` / `Student123!`.

## MySQL

MySQL service must be running, the database and least-privilege application user must exist, then set `DATABASE_URL` in `backend/.env` to the MySQL example. `Base.metadata.create_all` creates missing tables at backend startup; it does not migrate existing schema changes. The sample default is SQLite to make local onboarding possible. Never commit `.env` or use the demo secret/passwords in deployment.

Fee entries are simulated records only. No real payment processor is connected. Excel export and PDF marksheet endpoints require authentication. Uploaded student images are limited to 4 MB and JPEG/PNG/WebP.

## Verify

Frontend production build: `cd frontend; npm.cmd run build`.
Backend test suite: `cd backend; python -m unittest discover -s tests -v`.

## Database backup

For MySQL, use `mysqldump --single-transaction college_management > backup.sql` with a protected MySQL client configuration; restore with `mysql college_management < backup.sql`. Restrict backup file permissions and store it separately from the web server.
