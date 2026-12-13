# MediVerify AI

> **Educational demonstration only.** MediVerify demonstrates OCR-assisted medicine-label review, sample-catalogue matching, and a synthetic-data classifier. It does not authenticate real medicines, establish product provenance, or provide medical advice. For real medicine concerns, consult a pharmacist, the manufacturer, or the relevant regulator.

## Overview

MediVerify is a Flask web application that lets a user submit a medicine-label image, inspect OCR-extracted details, review possible catalogue matches, and run a demonstration verification against a local SQLite catalogue. It keeps original OCR values visible, asks the user to review suggestions, and presents the rule-based result separately from its synthetic-data machine-learning score.

The application currently lives in [`mediVerify project/`](mediVerify%20project/). This repository-level README is provided so GitHub displays the project overview on the repository landing page.

## Problem statement

Medicine labels may be difficult to read, and OCR can misread product names, strengths, batch identifiers, or dates. A misspelled field can make a catalogue lookup less useful. MediVerify demonstrates how OCR and explainable text similarity can help a person review those fields before submitting them to simple database checks.

Text similarity and database lookup do **not** establish product provenance, confirm packaging integrity, or authenticate a physical medicine.

## Project objectives

- Demonstrate a complete image-to-review-to-result workflow using a Flask web application.
- Show how OCR, deterministic field extraction, and lightweight NLP matching can support human review.
- Keep original OCR values visible and keep machine-generated suggestions separate from user-confirmed values.
- Compare submitted label fields with a clearly identified local sample catalogue.
- Separate rule-based database checks from an illustrative machine-learning score.
- Document setup, testing, data handling, and validation limits so results are reproducible and not overstated.

## Features

- Register and sign in to a local demo account; verification history is scoped to the signed-in user.
- Upload a label image or capture one with a camera-enabled browser.
- Preprocess the image with OpenCV, run OCR through the separately installed Tesseract engine, and extract likely label fields.
- Decode barcodes when a compatible zbar runtime is available.
- Review original OCR text, missing or uncertain fields, and possible medicine-name suggestions before continuing.
- Compare submitted details with the local sample catalogue using rule-based checks.
- View a dashboard, search verification history and the sample catalogue, and download PDF reports.
- Submit suspicious-product reports for administrator review.
- Show an additional Random Forest score trained on synthetic examples; it is separate from the database-based result.
- Restrict cross-origin requests unless explicit trusted origins are configured.

## Smart Medicine Label Intelligence

The Smart AI Medicine Assistant is a deterministic catalogue text-matching and field-review feature. It is not a generative AI service and does not determine authenticity.

- Normalizes Unicode, casing, punctuation, whitespace, and common dosage units.
- Compares the OCR medicine name with catalogue brand and generic names using scikit-learn `TfidfVectorizer` with character-boundary n-grams of 2-4 characters.
- Blends 85% cosine similarity with 15% token Jaccard overlap.
- Applies a 0.78 multiplier when detected dosage does not match the candidate dosage.
- Returns at most three candidates that meet the 0.45 minimum similarity threshold.
- Uses 0.72 as the threshold for a stronger text suggestion; scores from 0.45 to below 0.72 are treated as uncertain.
- Flags missing fields, low OCR confidence, malformed dates, and differences from the leading catalogue reference.
- Preserves original OCR values and displays suggested values separately for user review.

These are text-matching thresholds, not probabilities or authenticity confidence. A similar name or matching sample record is not proof about a physical medicine.

## OCR and NLP workflow

1. The upload route validates the image type and size, then saves it with a generated filename.
2. OpenCV converts the image to grayscale, applies Gaussian blur, and performs adaptive thresholding.
3. If Tesseract is installed, pytesseract extracts text and word-level confidence using page segmentation mode 6. The extracted lines are passed to regular-expression-based field extraction for medicine name, batch, manufacturer, and dates.
4. The medicine intelligence module normalizes the extracted name, ranks catalogue candidates with character TF-IDF cosine similarity and token overlap, and reviews missing or uncertain fields.
5. The interface shows original OCR values and suggestions separately; the user can correct fields and must review them before proceeding.
6. The verification module compares submitted values with the local sample database. Barcode decoding is optional and depends on a working zbar runtime.
7. The application returns the rule-based result and a separate synthetic-model score, and stores the verification in the signed-in user's history.

The OCR test uses generated, clearly typeset text. Real medicine-label photographs have not been validated, so the test result is only evidence that the software integration works on its test fixture.

## Machine-learning methodology

The bundled Random Forest is a demonstration classifier trained on generated data, not a model trained on real medicine packaging or verified counterfeit cases.

- Eight normalized features are used: OCR confidence, barcode presence, barcode match, name-match score, batch match, manufacturer match, expiry validity, and expiry match.
- `make_synthetic_data()` creates 500 reproducible feature rows with NumPy's random generator and seed 42. Labels are derived from a weighted feature score and explicit thresholds; they are synthetic labels, not observed outcomes.
- The illustrative score weights are 0.18 OCR confidence, 0.12 barcode presence, 0.12 barcode match, 0.20 name similarity, 0.15 batch match, 0.10 manufacturer match, 0.07 expiry validity, and 0.06 expiry match. Scores above 0.72 are labeled `genuine`, below 0.24 `fake`; other examples are `unknown` when name similarity is below 0.20 and `suspicious` otherwise.
- `train_model.py` uses a stratified 75/25 split (375 training rows and 125 test rows) and trains a Random Forest with 80 trees, `random_state=42`, and balanced class weights.
- The model artifact is `models/medicine_classifier.pkl`; the training script writes `reports/model_metrics.json` and `reports/classification_report.txt`.
- Run `python train_model.py` from the application directory to regenerate these outputs. It overwrites the saved model and report files; preserve copies first if you need the current artifacts.

The checked-in synthetic holdout report records 98.4% accuracy, 98.43% weighted precision, 98.4% weighted recall, and 98.33% weighted F1. The test labels are imbalanced (1 fake, 3 genuine, 95 suspicious, and 26 unknown examples), and labels are generated from the same illustrative rule used to create the data. **These numbers are not real-world OCR, medicine, or counterfeit-detection performance and must not be presented as such.**

## Technology stack

| Area | Technologies |
|---|---|
| Web application | Python, Flask, Flask-CORS, Werkzeug |
| Data | SQLite |
| OCR and image handling | Tesseract OCR, pytesseract, OpenCV, Pillow |
| Barcode support | pyzbar and a platform-compatible zbar runtime |
| Text matching and model | scikit-learn, NumPy, joblib |
| Reports and tests | ReportLab, pytest |
| User interface | HTML templates, CSS, vanilla JavaScript |

Python package versions and constraints are listed in [`mediVerify project/requirements.txt`](mediVerify%20project/requirements.txt). The saved classifier is tied to scikit-learn 1.9.0, which is pinned in that file.

## Architecture

```mermaid
flowchart LR
    Browser[HTML templates and JavaScript] -->|same-origin session requests| Flask[Authenticated Flask application]
    Flask --> Upload[Image validation]
    Upload --> CV[OpenCV preprocessing]
    CV --> OCR[Tesseract OCR]
    OCR --> Extract[Field extraction]
    Extract --> NLP[TF-IDF and cosine similarity]
    NLP --> Review[User reviews original values and suggestions]
    Review --> Rules[Rule-based sample-catalogue checks]
    Rules --> ML[Separate synthetic-data model score]
    Flask --> DB[(SQLite)]
    Rules --> DB
    DB --> Views[Dashboard, history, catalogue, reports]
```

By default, the browser frontend and API are served by the same Flask application. CORS is disabled unless an explicit origin allowlist is configured. The application stores local account, catalogue, and verification data in SQLite.

## Database structure

The app initializes a local SQLite database. Its main tables are:

| Table | Contents |
|---|---|
| `users` | Username, email, password hash, role, and account creation time |
| `categories` | Catalogue category names |
| `medicines` | Sample brand/generic names, batch, manufacturer, category, dates, barcode, and sample status |
| `verifications` | User-linked submitted fields, rule-based result, confidence fields, AI status, and optional image path |
| `fake_reports` | User-linked reports, submitted details, optional image path, and review status |

`verifications.user_id` and `fake_reports.user_id` reference `users.id`. The app seeds illustrative medicines on first run; the catalogue is local demo data, not an authoritative drug registry. Database files and uploaded label images are local/private data and should not be committed.

## Workflow

```mermaid
flowchart TD
    A[Register or sign in] --> B[Upload or capture label image]
    B --> C[Validate image and preprocess with OpenCV]
    C --> D[Run Tesseract OCR when installed]
    D --> E[Extract likely label fields]
    E --> F[Rank sample-catalogue names with TF-IDF and cosine similarity]
    F --> G[Review original OCR values and suggestions]
    G --> H[User edits and confirms reviewed fields]
    H --> I[Rule-based sample database comparison]
    I --> J[Separate synthetic Random Forest score]
    I --> K[Store result in user-scoped history]
    J --> L[Show result and explanations]
    K --> L
    L --> M[Dashboard, history, and PDF report]
```

## Screenshots

These are real screenshots of the running application, captured locally without personal or patient data.

### Sign-in

![MediVerify sign-in page](mediVerify%20project/screenshots/login.png)

### Create account

![MediVerify account registration page](mediVerify%20project/screenshots/register.png)

These captures show the sign-in and registration pages. They do not show verification results or dashboard data.

## Repository layout

This is the current GitHub layout; the repository-level README and ignore file are proposed additions, while the app remains nested:

```text
.
├── .gitignore
├── README.md
└── mediVerify project/
    ├── .env.example
    ├── .gitignore
    ├── AUDIT.md
    ├── LICENSE
    ├── Procfile
    ├── app.py
    ├── config.py
    ├── database/
    ├── models/
    ├── modules/
    ├── reports/
    ├── requirements.txt
    ├── screenshots/
    ├── static/
    ├── templates/
    ├── tests/
    ├── train_model.py
    └── uploads/
```

The nested folder is present because the application was committed below the Git repository root. To work with the app, change to `mediVerify project` after cloning. The proposed destination layout is the contents of `mediVerify project/` directly under `.` (including its `database/`, `models/`, `modules/`, `reports/`, `screenshots/`, `static/`, `templates/`, `tests/`, and `uploads/` directories). The root README and `.gitignore` remain at root and must be reconciled with the nested copies, not overwritten. For the safe migration procedure, see **Safe root-level migration** below.

## Installation and execution

The commands below are for Windows PowerShell. From the cloned repository root:

```powershell
Set-Location ".\mediVerify project"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create a local `.env` file from the example if needed:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

For local development, the default development secret is provided by the app. Before deploying anywhere beyond a local demo, set a unique `MEDIVERIFY_SECRET_KEY`, configure `FLASK_ENV=production`, and use HTTPS. The production app rejects a missing secret and marks session cookies secure. Do not commit `.env` or real user data.

To create a demo administrator, set `MEDIVERIFY_DEMO_ADMIN_PASSWORD` in `.env` **before the first database seed**. The initial admin username is `admin`; the password is stored as a Werkzeug hash. Without this setting, register a regular account through the app.

Start the application from the `mediVerify project` directory:

```powershell
python app.py
```

On first run, the app initializes its local SQLite database and seeds the illustrative catalogue. Open <http://127.0.0.1:5000>.

The project also provides explicit database scripts. Run them only for a new database or after backing up and reviewing any existing local database:

```powershell
python database\init_db.py
python database\seed_medicines.py
```

### OCR and barcode system dependencies

`pytesseract` is a Python wrapper; it does not install the Tesseract executable. Install Tesseract separately:

- **Windows:** Install Tesseract OCR. The default executable path in `config.py` is `C:\Program Files\Tesseract-OCR\tesseract.exe`. Set `TESSERACT_CMD` in the environment if yours is elsewhere.
- **Ubuntu/Debian:** `sudo apt update && sudo apt install tesseract-ocr`

If Tesseract is unavailable, image upload remains available but OCR may return no text. Barcode decoding also depends on the platform's zbar runtime; without it, barcode extraction may be unavailable.

## Configuration and local data

Configuration can be supplied through `.env` or environment variables:

| Variable | Purpose |
|---|---|
| `MEDIVERIFY_SECRET_KEY` | Flask session signing key; set a unique secret for deployment |
| `FLASK_ENV` | Environment mode; use `production` for deployment |
| `MEDIVERIFY_DATABASE_PATH` | SQLite database location |
| `MEDIVERIFY_UPLOAD_FOLDER` | Local upload directory |
| `TESSERACT_CMD` | Optional path to the Tesseract executable |
| `MEDIVERIFY_DEMO_ADMIN_PASSWORD` | Optional password used when initially creating the demo admin |
| `MEDIVERIFY_CORS_ORIGINS` | Optional comma-separated list of exact trusted origins |

The nested [`.gitignore`](mediVerify%20project/.gitignore) excludes local databases, secrets, uploaded images, and generated Python files. A root-level `.gitignore` has also been added because the repository itself is one directory above the app. Do not add a populated local database or private label images to Git.

The catalogue is demonstration data seeded locally by `database/seed_medicines.py`; it is not an authoritative or comprehensive drug registry. The saved model and synthetic evaluation reports are included as project artifacts.

## Safe root-level migration

The repository root currently contains the application under `mediVerify project/`. A safe migration should be done separately on a new branch, not by deleting the folder or dragging files over one another:

1. Make sure local changes are committed or backed up, then create a migration branch.
2. Review root-level name collisions first. Keep and review the repository-level `README.md` and `.gitignore` rather than overwriting them with the nested copies.
3. Use `git mv` for tracked application files that do not collide, retaining directories such as `database/`, `modules/`, `templates/`, and `tests/`. Compare the nested README and `.gitignore` with the reviewed root versions; merge any useful differences instead of overwriting either copy.
4. Review path-dependent configuration and deployment files, update README instructions, and run tests from the new root.
5. Inspect `git status`, the complete file tree, ignore behavior, and the proposed diff before committing. Only after verifying the moved app, resolve any remaining duplicate documentation or ignore files, then remove the empty nested directories.

This keeps the change reviewable and reversible. This documentation update does **not** move or delete any application files.

## Tests and checks

Run from the application directory after installing requirements:

```powershell
python -m pytest -q
python -m compileall -q app.py config.py database modules tests train_model.py
python -m pip check
```

Some OCR integration tests require Tesseract and may be skipped when it is unavailable. Generated-image tests check application integration, not real-world OCR accuracy.

### Validation results for this workspace

On December 13, 2026, the full test suite completed with **53 passed** and two upstream `pytesseract` deprecation warnings. The generated-label OCR integration test ran as part of that suite and passed; it uses a generated test image, not a photograph of real packaging. Python compilation also passed.

`pip check` was not clean in the currently active global Python environment: it reported conflicts involving unrelated installed packages such as EasyOCR, Streamlit, TensorFlow, and wsproto. This is not a clean environment installed from this project's `requirements.txt`; recreate the virtual environment from the manifest before treating dependency validation as complete.

## Future scope

- Validate OCR with a documented, consented set of real medicine-label photographs across image quality, orientation, packaging, and languages.
- Evaluate extraction and matching with field-level metrics and an independently labeled dataset.
- Replace or supplement the demo catalogue with a reliable, licensed, maintained source where legally and technically available.
- Improve batch and product provenance checks through verified, authorized data sources.
- Add accessibility and additional language support, then evaluate it with representative users and labels.
- Reassess model training only after trustworthy labeled data and an appropriate validation process are available.

## Limitations

- **Real-world OCR validation is pending.** Generated and synthetic test images do not establish OCR quality on real medicine packaging, under varied lighting, angles, print quality, or label languages.
- **The medicine catalogue is illustrative demonstration data.** It is limited, locally seeded, and is not synchronized with an authoritative, current medicine registry. A matching catalogue entry cannot confirm that a physical product or batch is genuine.
- **The classifier uses synthetic examples only.** Its reported metrics are not evidence of clinical, regulatory, commercial, or counterfeit-detection performance.
- **Text similarity is not authenticity confidence.** OCR can omit or misread fields; any suggested match must be checked against the package.
- **Barcode support is conditional** on a readable image and an installed zbar-compatible runtime; a decoded barcode alone does not establish provenance.
- **The app is not a medical device or an emergency resource.** Do not use its output to make treatment decisions or as a substitute for professional advice.
- A user-submitted suspicious-product report is pending review, not a confirmed counterfeit finding.

## License

The repository already includes the MIT License at [`mediVerify project/LICENSE`](mediVerify%20project/LICENSE), which is suitable for the reusable project source as currently licensed. It has not been duplicated or changed.
