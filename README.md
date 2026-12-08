# NEXORA Vote

**Verify Identity. Protect Integrity.**

NEXORA Vote is a local-first election administration and voting prototype by **Deepak S**. It is the third product in the NEXORA family. Use it for simulated elections with consenting test participants.

[![Tests](https://github.com/deepak-dev7/nexora-vote/actions/workflows/ci.yml/badge.svg)](https://github.com/deepak-dev7/nexora-vote/actions/workflows/ci.yml) · [MIT License](LICENSE)

![NEXORA Vote administration dashboard with fictional demonstration data](docs/screenshots/operations-overview.png)

[First-launch setup](docs/screenshots/first-launch.png) · [Voting terminal on mobile](docs/screenshots/voting-terminal-mobile.png) · [Published results](docs/screenshots/published-results.png)

## Run from source on Windows

Install 64-bit Python 3.13 and Git, then run the following commands in PowerShell.

```powershell
git clone https://github.com/deepak-dev7/nexora-vote.git
cd nexora-vote
py -3.13 -m venv .venv
& .venv/Scripts/python.exe -m pip install -r requirements.txt
& .venv/Scripts/python.exe scripts/fetch_models.py
& .venv/Scripts/python.exe run.py
```

The launcher migrates the database and opens [NEXORA Vote on localhost](http://127.0.0.1:8765). It prints the actual address if the default port is occupied. On first launch, set up the organization and create an administrator password. Check **Use a fictional demo workspace** to initialize Northlight College, 30 fictional participants, and three sample elections. There are no preset credentials.

Runtime data lives under `%LOCALAPPDATA%\NEXORA Vote`. The database is `nexora.sqlite3` and the session and template keys are kept in separate files under `keys`. Set `NEXORA_DATA_DIR` to give a demonstration its own workspace.

## Try the complete workflow

1. In a demo workspace, open the **Student Council Election** details and confirm its open status. In a fresh workspace, create a draft, register at least one candidate per position, assign eligible participants, and open the election.
2. Register a fictional or consenting participant. Select **Enroll face** on their record and let the participant review the consent screen before starting the camera. Officer verification is available for any eligible participant.
3. Open the voting terminal in a separate browser profile or private window. In the fictional demo, use `DEMO-001` in the **Student Council Election**. Select **Request officer verification**.
4. Match the code presented by the participant with the correct pending request in **Verification**. Follow the organization’s procedure and record the decision. The participant selects **Check approval**.
5. Choose a candidate per position, review the ballot, and explicitly submit. The terminal displays a generic confirmation, and the database rejects a second ballot for the same participant and election.
6. Close voting and publish results from the election details. Open **Results & reports** for candidate totals, turnout, CSV, PDF, and printable views.

To try CSV import, use [sample-voters.csv](sample-voters.csv) in **Voter registry → Import CSV**. It contains 30 fictional registrations with distinct IDs from the built-in demo.

## What it includes

- Staff accounts, server-side role checks, password changes, session expiry, CSRF protection, and login throttling.
- Participant registry and CSV import, consent records, protected face enrollment, and officer verification.
- Multiple ballot positions, scheduled voting windows, frozen ballot configuration, and explicit ballot review and confirmation.
- Database constraints and a single transaction for participation, ballot storage, and authorization consumption.
- Aggregate analytics, publication controls, audit events, and CSV, PDF, and print reports. All dashboard and report metrics are calculated from SQLite records.
- Local frontend assets and model inference. Node is only needed to rebuild frontend assets.

## Technology

| Area | Components |
|---|---|
| Server | Python 3.13, Flask, Flask-Login, Flask-WTF, Waitress |
| Data | SQLAlchemy, SQLite with foreign keys and WAL, Flask-Migrate/Alembic |
| Vision | OpenCV DNN, YuNet face detection, SFace face embeddings, NumPy |
| Interface | Jinja2, locally compiled Tailwind CSS, local Inter, Lucide, Chart.js, MediaDevices |
| Reports and release | ReportLab, PyInstaller, Inno Setup |

The vision pipeline checks for one usable face, aligns it to the model’s landmarks, and extracts a normalized 128-dimensional embedding. Enrollment combines three samples into an encrypted template. Verification compares one frame with the template for the claimed voter ID using cosine similarity. See [face recognition](docs/FACE_RECOGNITION.md) for the model versions, threshold, and test scope.

## Testing and installer

Install the development dependencies before running tests or building the installer.

```powershell
& .venv/Scripts/python.exe -m pip install -r requirements-dev.txt
& .venv/Scripts/python.exe -m pytest -q
& .venv/Scripts/python.exe scripts/browser_smoke.py
& .venv/Scripts/python.exe run.py --check
powershell -ExecutionPolicy Bypass -File scripts/build-windows.ps1
```

The Edge smoke test creates an isolated fictional workspace and regenerates the screenshots. The Windows installer build writes `installer/output/NEXORA-Vote-Setup-1.0.0.exe`. See [installation](docs/INSTALLATION.md) and [the test report](docs/TEST_REPORT.md) for verified platforms and remaining checks.

## Privacy and scope

Camera frames are processed in memory. Enrollment templates are sensitive personal data and remain subject to consent, expiry, and deletion. Local administrators with sufficient disk access can correlate records and obtain keys. This educational prototype has no cryptographic guarantee of ballot anonymity, spoof resistance, coercion resistance, or end-to-end verifiability. Use it only for simulated elections.

[Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE.md) · [Privacy](docs/PRIVACY.md) · [Security](docs/SECURITY.md) · [User guide](docs/USER_GUIDE.md) · [Interview guide](docs/INTERVIEW_GUIDE.md) · [Third-party licenses](docs/THIRD_PARTY.md)
