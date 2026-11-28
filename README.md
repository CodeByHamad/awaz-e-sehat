<div align="center">
  <img src="frontend/public/icon-192.png" width="96" height="96" alt="Awaz-e-Sehat app logo">
  <h1>Awaz-e-Sehat · SehatPulse AI</h1>
  <p lang="ur" dir="rtl"><strong>آوازِ صحت</strong></p>
  <p>Guided symptom intake, care navigation, and personal health records in English and Urdu.</p>
  <p>
    <img alt="React" src="https://img.shields.io/badge/frontend-React-087EA4">
    <img alt="FastAPI" src="https://img.shields.io/badge/backend-FastAPI-007D73">
    <img alt="SQLite" src="https://img.shields.io/badge/database-SQLite-225B78">
    <img alt="Railway" src="https://img.shields.io/badge/hosting-Railway-25233A">
  </p>
  <p><strong><a href="https://awaz-e-sehat-production.up.railway.app">Live Demo</a> · <a href="https://github.com/CodeByHamad/awaz-e-sehat/releases/tag/hackathon-demo-video">Watch Demo Video</a> · <a href="docs/Awaz-e-Sehat.pdf">Presentation</a></strong></p>
  <p>The 66-second MP4 is available under Assets on the video release page.</p>
</div>

## Problem and solution

Patients can struggle to communicate symptoms across languages, find an appropriate clinician, and keep track of prescriptions and follow-ups. Awaz-e-Sehat brings these tasks into a single profile. Its consultation recognises selected English, Urdu, and Roman Urdu symptom phrases and checks emergency rules before optional AI intake. This is a healthcare prototype. Use fictional information in the public demo.

## Application showcase

Screenshots from the running application using guest mode and a fictional patient profile.

| Desktop overview | Guest consultation | Mobile overview |
| --- | --- | --- |
| <img src="docs/showcase/overview.png" width="360" alt="Awaz-e-Sehat desktop overview"> | <img src="docs/showcase/consultation.png" width="360" alt="Guest consultation with fictional symptoms"> | <img src="docs/showcase/mobile.png" width="160" alt="Awaz-e-Sehat mobile overview"> |

| Weekly nutrition | Exercise planner | Documents |
| --- | --- | --- |
| <img src="docs/showcase/nutrition.png" width="280" alt="Weekly vegetarian meal plan for a fictional patient"> | <img src="docs/showcase/exercise.png" width="280" alt="Weekly exercise planner"> | <img src="docs/showcase/documents.png" width="280" alt="Document review and prescription tools"> |

## Implemented features

| Area | What the application does |
| --- | --- |
| Consultation | Supports guest and signed-in intake, clarifying questions, selected symptom patterns, urgency guidance, emergency overrides, optional AI extraction, saved encounters, and PDF summaries. Voice capture and transcription are available with a configured speech provider. |
| Medications | Offers a limited, curated set of OTC options after context checks. Users can record medicines, log doses, and save what previously helped. Later consultations can surface matching history. |
| Doctor and pharmacy directories | Finds providers by specialty and city or approximate browser location, shows maps and listing links where available, and reveals additional results. The pharmacy tool checks supported products for published price and stock information. |
| Documents | Reads text PDFs and PNG/JPEG images. Test-report review explains readable results and printed ranges. Prescription review extracts an editable medicine, dose, and timing table with optional Urdu-column OCR. Confirmed prescriptions appear in Health History. |
| Reminders and recovery | Separately saves prescriptions and checks pharmacy listings. User-confirmed medication schedules can repeat reminders every 30 minutes until a dose is marked done while the app is open. Recovery records symptom changes and supports follow-up reminders. |
| Nutrition and exercise | Generates seven-day meal and activity plans, with local fallbacks and optional AI. The exercise workflow considers goals, schedule, equipment, conditions and readiness. It includes a timer, repeat sessions and workout logs. |
| Cycle Care | Optional tracking for female profiles. Saves confirmed dates and symptoms, projects dates, displays calendar markers, shows dashboard reminders and prompts for completed-cycle details. Sharing cycle context with the optional AI requires consent. |
| Accounts and records | Email/password accounts, profile editing, history, pass-through Google and Apple sign-in and password-reset email when configured, account export/deletion, and a temporary revocable QR emergency passport. |
| Demo and accessibility | Fictional patient and clinician review flow, keyboard-accessible controls, dark mode, responsive layouts, partial Urdu/RTL localization, and an offline shell for public UI assets. |

**Partial or configuration-dependent.** External AI, voice transcription, Google Places, Google/Apple sign-in and reset email require their respective configuration. Directory and pharmacy coverage vary. Scanned PDFs without text may need to be supplied as images. Handwriting, bilingual OCR and unlisted medicine formats may need manual correction. The clinical review queue uses synthetic records. Notifications operate while the app is open.

**Outside the current release.** Clinical validation, real clinician onboarding, verified prescriptions issued through the app, full Urdu localization, closed-app push notifications, and formal clinical security/compliance certification. There is no standalone acoustic cough-screening feature. Cough remains a text/voice symptom in consultation.

## System architecture

~~~mermaid
flowchart LR
    Browser[React and TypeScript browser app] -->|Same-origin HTTPS| API[FastAPI on Railway]
    API --> Auth[Session and profile access checks]
    Auth --> Records[Profiles, history and wellness plans]
    Records -->|SQLAlchemy| SQLite[(SQLite)]
    Auth --> Documents[PDF and image review]
    Documents -->|Confirmed prescriptions| Records
    API --> Consultation[Consultation and emergency rules]
    Consultation -->|Saved encounters| Records
    Consultation -.->|Optional structured intake| Model[Configured AI provider]
    Records -.->|Optional planning| Model
    API --> Directory[Doctor and pharmacy lookup]
    Directory --> Listings[Marham and pharmacy websites]
~~~

## Innovation and provenance

The repository-specific contributions are the consultation workflow that uses history and emergency rules, the safety-gated medicine and directory handoffs, structured prescription review and saved dose reminders, and the integration of cycle and fitness records with daily wellness tools. It combines existing libraries, provider APIs and models. The project did not train an original diagnostic or speech model. This repository's initial import represents the available source snapshot. Earlier Git history was unavailable in the workspace, so competition-window provenance has not been verified. The team must substantiate its work for November 16–28, 2026 with authentic evidence. [Submission checklist](SUBMISSION_CHECKLIST.md)

## External services and artifacts

| Railway audit status | Integrations |
| --- | --- |
| Verified live | Marham doctor listings and supported pharmacy listings with published prices. |
| Local workflows verified | Rule-based consultation, medication guidance, diet, exercise, Cycle Care, and typed document review. |
| Optional, unavailable at audit | Gemini and other model-backed features, grounded search, Google Places, configured OCR and voice transcription, Google and Apple sign-in, and password-reset email. |

| Service | Actual use and conditions |
| --- | --- |
| Google Gemini API | Optional structured intake, OTC option ranking, nutrition and exercise planning, document/cycle guidance, and voice transcription. Gemini Google Search grounding is a separate pharmacy search mode. Features may send selected profile context or consented document text/audio to the provider. |
| OpenAI API / OpenAI-compatible endpoint | Optional structured model calls through the OpenAI SDK for application tasks. OpenAI Codex and ChatGPT development assistance is a separate disclosure below. |
| Brave Search API | Optional pharmacy product discovery. |
| DVAGO, Dawaai, Ailaaj and Medlife | Published pharmacy product pages and structured offers where readable. These are website lookups and links. Prices, package sizes, and stock may change. |
| Google Places API | Optional text search for nearby healthcare listings. |
| Marham, OpenStreetMap, Private.coffee Overpass, GeoNames | Marham public provider pages, OpenStreetMap tiles and map attribution, an Overpass facility query, and a small Pakistan city coordinate list attributed to GeoNames. Google Maps/Search links open an external page on click. |
| Google identity and Sign in with Apple | Optional OAuth/OpenID Connect authorization, code exchange and token key retrieval. Apple web login needs a registered HTTPS callback. |
| Configured SMTP service | Sends password-reset mail over TLS when configured. The repository does not select a mail vendor. |
| Railway | Hosts the public React and FastAPI application and terminates public HTTPS. |
| Shields.io | Renders static technology labels on this README. |
| jsDelivr | FastAPI's development Swagger UI and ReDoc pages load their frontend assets from this CDN. Production disables the documentation routes. |
| RapidAI / PaddleOCR model distribution | RapidOCR loads packaged models and can fetch the Arabic-script recognition model from its upstream source. Documents are processed locally unless the user enables AI review. |
| Optional local Faster-Whisper model | Transcribes consultation speech with a separately supplied CTranslate2 model. Model weights and their licenses are supplied by the operator. |

Provider names identify integrations and sources. They do not imply partnership or endorsement. API credentials and live service results were not supplied for this local verification.

## Technology stack

React and TypeScript run in the browser. FastAPI and SQLAlchemy provide the API and persistence layer. SQLite stores profiles and records. Vite builds the frontend, and Docker packages the frontend and API for deployment.

### Libraries and frameworks

| Manifest | Direct dependencies and purpose |
| --- | --- |
| Frontend runtime | **React** and **React DOM** for UI, **Leaflet** for maps, **Lucide React** for icons. |
| Frontend tooling | **TypeScript**, **Vite**, **Playwright Core**, and type definitions for React, React DOM and Leaflet. The npm lockfile records transitive dependencies. |
| Backend HTTP and data | **FastAPI**, **Starlette**, **Uvicorn**, **Pydantic**, **SQLAlchemy**, **HTTPX**, **python-dotenv**, **python-multipart**, **argon2-cffi**, **PyJWT[crypto]** with **cryptography**, and **tzdata** for Windows. SQLite is provided by Python. |
| Backend document, speech and model integration | **ReportLab**, **qrcode[pil]** with **Pillow**, **pypdf**, **RapidOCR**, **ONNX Runtime**, **python-bidi**, **Faster-Whisper**, **Google Gen AI SDK**, and **OpenAI Python SDK**. RapidOCR/Faster-Whisper and their dependencies also use components such as NumPy, OpenCV, CTranslate2 and PyAV. **Tesseract** is an optional separately installed OCR executable. |
| Tests | **pytest** with the FastAPI/Starlette test client, and Playwright Core with installed Chrome/Chromium. |

The Python dependency file lists directly installed packages. Pydantic, Pillow and NumPy are named explicitly because application code imports them. Platform-conditional and transitive packages are resolved by pip.

### UI, assets, datasets, and acknowledgments

React views and CSS are project-specific and use Leaflet and Lucide. The source includes a local PWA icon pair and official [Google sign-in artwork](https://developers.google.com/identity/branding-guidelines) and [Apple sign-in artwork](https://developer.apple.com/design/human-interface-guidelines/sign-in-with-apple). The UI uses system fonts with local font fallbacks. OpenStreetMap attribution is present on the map. No external clinical dataset is bundled. Demo cases and documents are fictional. Public references in the code include WHO, CDC, NHS, NIDDK, MedlinePlus, DailyMed, and the American Diabetes Association.

### AI development assistant disclosure

OpenAI Codex and ChatGPT were used as development assistants for code, debugging, verification and documentation. This disclosure does not establish when code was written or which competition-window claims can be substantiated.

## Run on Windows

Use Python 3.13 and Node.js 22. The Windows verification environment used Python 3.13.11 and Node.js 22.22.0.

~~~powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Copy-Item .env.example .env
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
& .\scripts\start.ps1
~~~

Open http://127.0.0.1:8000. FastAPI docs are under /docs. For frontend development, run `npm.cmd run dev` in `frontend` with the backend running. The Vite development server uses port 5173 and proxies API requests to the backend.

### Environment

Copy [.env.example](.env.example) and edit your local copy. Use one SQLite database per environment. Configure only the optional features you plan to use.

| Variables | Purpose |
| --- | --- |
| `APP_ENV`, `PUBLIC_APP_URL`, `ALLOWED_ORIGINS`, `COOKIE_SECURE` | Set production mode, the trusted public HTTPS origin and secure cookies. Local HTTP uses the development defaults. |
| `DATABASE_URL`, `DEMO_MODE`, `PORT` | Storage, fictional account seeding and container listen port. |
| `AI_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL` | Gemini API; setting the Gemini key/model can also enable the Gemini voice fallback. |
| `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | OpenAI or an OpenAI-compatible server. Set `AI_PROVIDER=openai` for OpenAI. Leave it empty for the compatible settings. |
| `GOOGLE_PLACES_API_KEY`, `SEARCH_PROVIDER`, `SEARCH_API_KEY` | Places and pharmacy discovery. The supported search provider values are `gemini` and `brave`. |
| `VOICE_MODEL_PATH`, `TESSERACT_COMMAND` | Optional local transcription model directory and OCR command. Without Tesseract, image OCR uses RapidOCR. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google login. Register `PUBLIC_APP_URL` plus `/api/v1/auth/social/google/callback` in the provider console. |
| `APPLE_SERVICES_ID`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY` | Apple login. Register `PUBLIC_APP_URL` plus `/api/v1/auth/social/apple/callback`. The signing key can use literal or escaped newlines. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_SSL` | Password-reset email transport. SMTP uses STARTTLS unless implicit TLS is selected. |

### Live hackathon deployment

Railway serves the built React frontend and FastAPI API on the same HTTPS origin. The audit verified the landing page, `/health`, and `/ready`. The public deployment currently has shared demo accounts disabled. Register a disposable account with fictional information for a walkthrough. The public configuration endpoint reported model-backed AI, Google Places, grounded search, OCR configuration, and voice transcription unconfigured. Marham's Lahore dermatology lookup returned live listings.

Set `APP_ENV=production`, `COOKIE_SECURE=true`, and both `PUBLIC_APP_URL` and `ALLOWED_ORIGINS` to `https://awaz-e-sehat-production.up.railway.app`. Use `/ready` for deployment health checks. The Dockerfile defaults to `sqlite:////data/sehatpulse.db`. The actual Railway volume mount and database path require dashboard or service-shell access to verify. `/ready` only shows that the running app can reach its database. Before touching storage, confirm the current path and mount, create and verify a consistent SQLite backup, rehearse restore on a separate service, and plan rollback. [Railway volumes](https://docs.railway.com/volumes)

### Production deployment

Use a single instance with a writable persistent volume for SQLite. The [Dockerfile](Dockerfile) builds the frontend and serves it and the API from one non-root container. Put it behind an HTTPS reverse proxy or a container host that terminates TLS. Docker has not been exercised in the supplied Windows workspace.

1. On the host, build the image with `docker build -t awaz-e-sehat .`.
2. Create a named volume with `docker volume create sehat-data`. For a host-provided or bind-mounted directory, grant write access to UID 10001. Start with a fresh database for any public demo.
3. Create a private production env file. Set `APP_ENV=production`, `COOKIE_SECURE=true`, and set `PUBLIC_APP_URL` and `ALLOWED_ORIGINS` to the actual HTTPS origin. Use `DATABASE_URL=sqlite:////data/sehatpulse.db`. Leave `DEMO_MODE=false` unless this is a separate fictional-data demo.
4. For a reverse proxy on the same host, run `docker run -d --restart unless-stopped --name awaz-e-sehat --env-file .env.production -p 127.0.0.1:8000:8000 -v sehat-data:/data awaz-e-sehat`. Send HTTPS traffic to the local port. For a managed container host, instead set its service port and mount a persistent disk at `/data`.
5. Verify /health, /ready, the built UI, same-origin sign-in, and a complete fictional consultation on the public URL. Verify every provider you enable and add the resulting URL to this README and the submission form.

The app creates missing database tables on startup. It does not perform schema migrations for arbitrary older databases. Back up the database before upgrades. Do not copy the local development database, private uploads or .env into the image or public repository.

### Test and demonstrate

Verified in this Windows workspace with a disposable database: the production frontend bundle, 49 backend tests, both Chrome smoke suites, and local production-mode checks for readiness, origin validation and Secure session cookies. These checks did not use live provider credentials or a deployed container.

The Railway audit separately verified health probes, the public wellness browser workflow, secure cookies, cross-account denial, and selected pharmacy and directory results. A synthetic account could not sign in after a later push. The Railway volume and backup procedure remain open verification items. [Submission checklist](SUBMISSION_CHECKLIST.md)

~~~powershell
& .\.venv\Scripts\python.exe -m pytest -q
Push-Location frontend
npm.cmd run build
Pop-Location
~~~

For browser tests, use a separate demo database. Set `DEMO_MODE=true` and `DATABASE_URL=sqlite:///./.runtime/demo-verification.db` before running the backend and set `ALLOWED_ORIGINS` to include its exact origin. The scripts use `APP_URL` and `CHROME_PATH` when set. Run `npm.cmd run test:browser` from `frontend`, and run `node tests/wellness-smoke.cjs` from the same directory for the wellness and medication-history flow.

In demo mode, startup seeds **Ali** and **Dr. Noor** with fictional records. Their emails are `patient@demo.sehatpulse.test` and `doctor@demo.sehatpulse.test`. Both use the public demo-only password `SehatDemo2026!`. Use **Explore patient demo** on Overview. Do not enter real information into a shared demo account. The walkthrough and fictional document examples are in [DEMO_SCRIPT.md](DEMO_SCRIPT.md) and [docs/demo.md](docs/demo.md).

## Medical safety and privacy

The project is an educational prototype. Its symptom matching, medication checks, exercise screening, OCR and reference-interval review cover limited scenarios. Use a clinician or pharmacist for individualized decisions. Emergency prompts do not rule out an emergency. Confirm medicine names, doses, dates, and timings against the prescription before enabling reminders. Cycle projections are estimates and are unsuitable for contraception.

Records are tied to a signed-in profile and stored in SQLite. The application uses hashed passwords, server-side sessions and ownership checks. When configured and explicitly allowed, external providers can receive relevant symptom, voice or document data. A shared QR passport exposes the selected profile summary to anyone who holds the temporary link. Database-at-rest encryption, clinical compliance, formal security review, and production retention operations are outside the current implementation. Use fictional data for the public competition demo.

## Team and contributors

- **Imran Hammad**
- **Anika Khan**

The submitting team confirmed these names. The repository is hosted under [CodeByHamad](https://github.com/CodeByHamad). [Submission checklist](SUBMISSION_CHECKLIST.md) · [Demo rehearsal script](DEMO_SCRIPT.md)
