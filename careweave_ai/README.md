# CareWeave AI — Local Healthcare Continuity Prototype

**Tagline:** Connecting Healthcare. Continuing Care. Protecting Lives.

CareWeave AI is a locally runnable demonstration of a healthcare continuity and coordination platform. It brings patient-entered and provider-entered records, reminders, appointments, a care timeline, and transparent workflow-gap signals into one workspace.

> **Safety boundary:** This is a fictional-data prototype, not a medical device, EHR, clinical decision support system, or emergency service. It does not diagnose, prescribe, recommend medicines, or decide which conflicting medical record is correct. AI/care-gap output is a simulated workflow demonstration and requires human verification. Never enter real patient data into this demo.

## 1. Features

- Patient, doctor, hospital and administrator demo portals.
- English, Telugu and Hindi interface language selector.
- Patient registration by hospital/admin demo role.
- User-entered medical record notes and optional document uploads.
- User-created reminders with configurable category, date/time and language.
- **Recorded voice reminders:** record with the browser microphone, preview, save to the local server, and play back later.
- No medication defaults: no medicine, dosage, or schedule is created automatically. Medicine reminders can only be entered by the user based on an existing clinician-approved instruction.
- Reminder states: pending, completed, paused; an unacknowledged reminder is not treated as proof of a missed medicine/task.
- Appointment management, care journey timeline, care-gap workflow demo, and admin audit log.
- SQLite persistence across refreshes; uploaded files stored locally.
- FastAPI OpenAPI docs at `/docs`.

## 2. Architecture

```text
Browser (responsive HTML/CSS/JavaScript)
   |  REST API + bearer demo token
   v
FastAPI application (main.py)
   |-- Authentication and role checks
   |-- Patient records and local file upload
   |-- Reminder and recorded-audio management
   |-- Appointment and care journey services
   |-- Simulated care-continuity rules (not medical AI)
   |-- Audit log
   v
SQLite (careweave.db)       Local uploads (/uploads)
```

The prototype uses a lightweight browser frontend rather than React/Vite so it runs without Node.js. The API is separated from the UI and can later support a React frontend. SQLite tables are designed with integer IDs and relational ownership fields; a production migration should introduce PostgreSQL, migrations, tenant isolation and stronger access policies.

## 3. Folder structure

```text
careweave_ai/
├── main.py                 FastAPI backend and API routes
├── requirements.txt        Python dependencies
├── .env.example            Optional future LLM configuration
├── README.md               Setup, architecture, safety and test notes
├── run_windows.bat         Windows launch helper
├── run.sh                  macOS/Linux launch helper
├── app/                    Reserved for future modular services
├── static/
│   ├── index.html          Single-page app shell
│   ├── style.css           Responsive design system
│   └── app.js              UI, translations and API integration
├── uploads/                Uploaded records and recorded reminder audio
└── careweave.db            Created automatically on first run
```

## 4. Run locally (Windows)

Python 3.10+ is recommended. Python 3.11 or 3.12 is a good choice for a stable environment.

1. Extract the ZIP file.
2. Open PowerShell in the extracted `careweave_ai` folder.
3. Create and activate a virtual environment:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If Python 3.11 is not installed, use `python -m venv .venv` with your installed Python version.

4. Install dependencies:

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

5. Start the server:

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

6. Open **http://127.0.0.1:8000**. API documentation: **http://127.0.0.1:8000/docs**.

The first start creates `careweave.db` and fictional demo accounts. The database persists after restarting. To reset all demo data, stop the server and delete `careweave.db`; it will be recreated on the next start. Uploaded files are in `uploads/` and can be deleted separately.

### Demo credentials

All demo accounts use password: `CareWeave@123`

| Portal | Email |
|---|---|
| Patient | `patient@careweave.demo` |
| Doctor | `doctor@careweave.demo` |
| Hospital | `hospital@careweave.demo` |
| Administrator | `admin@careweave.demo` |

A hospital/admin can register additional patient demo accounts from the Patients page. The registration response displays the temporary password.

## 5. Recorded voice reminder instructions

1. Sign in as the patient or an authorized demo care role.
2. Open **Voice reminders → Create reminder**.
3. Enter the reminder title, details, type, language and date/time yourself.
4. Save it. No medicine is pre-populated.
5. Select **+ Voice**, allow microphone access, start recording and speak the reminder.
6. Stop, preview and save the recording. It is stored under `uploads/` and can be played from the reminder card.

Microphone recording requires a secure browser context. `http://localhost` and `http://127.0.0.1` are treated as secure contexts by modern browsers. If deployed elsewhere, configure HTTPS. Audio support depends on the browser's MediaRecorder implementation.

## 6. API overview

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/login` | Demo login |
| GET | `/api/me` | Current user |
| GET | `/api/dashboard` | Role dashboard summary |
| GET/POST | `/api/records` | List/create records |
| POST | `/api/records/{id}/file` | Attach source document |
| GET/POST | `/api/reminders` | List/create reminders |
| POST | `/api/reminders/{id}/voice` | Attach recorded voice |
| PATCH/DELETE | `/api/reminders/{id}` | Update/delete reminder |
| GET/POST | `/api/appointments` | List/create appointments |
| PATCH | `/api/appointments/{id}` | Update appointment status |
| GET | `/api/journey` | Combined timeline |
| GET | `/api/ai/care-gaps` | Simulated workflow signals |
| GET/POST | `/api/patients` | Patient directory/registration |
| GET | `/api/audit` | Admin audit history |
| GET | `/api/health` | Health check |

All endpoints except `/`, `/api/login`, and `/api/health` require `Authorization: Bearer <token>`.

## 7. Testing

After starting the server:

```powershell
# Health endpoint
Invoke-RestMethod http://127.0.0.1:8000/api/health

# Login
$body = @{ email='patient@careweave.demo'; password='CareWeave@123' } | ConvertTo-Json
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/login -ContentType 'application/json' -Body $body
$headers = @{ Authorization = "Bearer $($login.token)" }

# Dashboard
Invoke-RestMethod http://127.0.0.1:8000/api/dashboard -Headers $headers

# Reminder creation (use an ISO local datetime string)
$rem = @{ title='Call the clinic'; details='Reminder entered by the patient'; reminder_type='personal'; due_at='2027-01-10T09:00'; language='en' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/reminders -Headers $headers -ContentType 'application/json' -Body $rem
```

Manual UI checks: login/logout for all four roles; switch languages; create and refresh a record; attach a file; create a reminder; record/preview/save/play audio; mark reminder complete and reopen; create/complete appointment; view care journey and care signals; register a patient as hospital; inspect audit log as admin.

## 8. Important prototype limitations and production roadmap

This is an evaluation-ready local prototype, not production-ready healthcare infrastructure. Before real deployment:

- Replace in-memory demo tokens with short-lived signed access tokens, refresh-token rotation, password hashing with Argon2/bcrypt, MFA, account recovery and session revocation.
- Enforce organization/tenant scoping, patient consent, least-privilege authorization and record-level access checks on every endpoint. The current role checks are demonstration-level and are not sufficient for real clinical data.
- Add encryption at rest and in transit, secure secret management, malware scanning, upload MIME/size validation, backups, retention/deletion workflows and tamper-evident audit logging.
- Add formal consent capture and revocation, caregiver delegation, data access history, verified provider onboarding and breach response.
- Use PostgreSQL migrations, background jobs, notification delivery, monitoring, rate limiting and automated tests.
- Build OCR extraction with confidence values and source-page references; never silently treat OCR output as verified clinical facts.
- Connect an LLM only through a reviewed, configurable provider with privacy controls, source-grounded outputs and clinician approval. The current engine is rules-based simulation, not a connected LLM.
- Obtain legal, clinical and security review for applicable Indian data-protection and healthcare requirements. ABDM/ABHA integration is not implemented or claimed here; it requires approved onboarding, standards conformance and authorized integrations.

## 9. Health and wealth message

**Health is wealth — protect it every day.**  
**Better coordination today. Healthier tomorrows.**
