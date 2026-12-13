# MediVerify — Medicine Label Verification Demo

MediVerify is an educational Flask application that demonstrates how medicine-label OCR, a local sample catalogue, explainable text matching, and rule-based checks can be combined in a review workflow. Users can upload or capture a label, inspect extracted fields and suggestions, edit the values, and submit them to the existing verification engine.

> **Important:** This is an educational demonstration, not a medical device or an authoritative source of medicine authenticity. Its sample catalogue and synthetic classifier cannot establish whether a real medicine is safe or genuine. Confirm concerns with a pharmacist, manufacturer, or regulator.

## Problem statement

Medicine labels can be hard to read, and OCR can misspell product names or omit batch and date fields. A text match against a catalogue can help a person notice possible spelling differences, but cannot establish a product's provenance or authenticity.

## Objectives

- Demonstrate a complete image-to-review-to-verification workflow.
- Preserve original OCR values and make suggestions explicit and user-reviewed.
- Compare submitted label details with a local, clearly identified sample catalogue.
- Keep database decisions separate from the demonstration-only machine-learning score.
- Make the application's data, limitations, and setup reproducible for reviewers.

## Features

- Session login and account registration with Werkzeug password hashing.
- Medicine label image upload and webcam capture.
- OpenCV preprocessing, optional Tesseract OCR, regex field extraction, and optional barcode decoding.
- Smart AI Medicine Assistant for explainable catalogue name suggestions and OCR field review.
- Rule-based sample-record checks with genuine, suspicious, fake, unknown, and expired outcomes.
- Synthetic-data Random Forest prediction, saved locally with joblib.
- User-scoped verification history and dashboard, medicine catalogue, PDF reports, and fake-product reporting with an admin review workflow.
- Responsive dark interface with a sidebar, result badges, loading states, and error notifications.

## Technology stack

Python 3.10+, Flask, Flask-CORS (opt-in allowlist), SQLite, OpenCV, pytesseract/Tesseract, pyzbar, scikit-learn, NumPy, joblib, ReportLab, HTML, CSS, and vanilla JavaScript.

## System architecture

```mermaid
flowchart LR
    Browser[Flask templates and JavaScript] -->|same-origin requests, CSRF| App[Authenticated Flask routes]
    App --> Upload[Upload validation]
    Upload --> CV[OpenCV preprocessing]
    CV --> OCR[pytesseract and Tesseract]
    OCR --> Fields[Original OCR fields]
    Fields --> NLP[TF-IDF and cosine similarity]
    NLP --> Review[User reviews suggestions]
    Review --> Verify[Rule-based sample-record checks]
    Verify --> Risk[Synthetic-data ML risk score]
    App --> DB[(Local SQLite database)]
    Verify --> DB
    DB --> UI[History, dashboard, reports]
```

By default, the browser frontend and API are same-origin. Cross-origin access is disabled unless explicit trusted origins are configured.

## AI-Powered Smart Medicine Label Intelligence

The assistant addresses common OCR label issues such as spelling mistakes, uncertain dosage text, and missing or malformed label fields. It compares OCR output with the local medicine catalogue and returns up to three possible product-name matches. The assistant preserves the original OCR values and never silently replaces them; users must choose and review any suggestion before sending values to the existing rule-based verification workflow.

### NLP methodology

1. Normalize case, Unicode, punctuation, whitespace, and common dosage units (`0.5 g` and `500 mg` normalize to the same dosage).
2. Tokenize normalized text on whitespace and build character-boundary n-grams using scikit-learn's `TfidfVectorizer`.
3. Use cosine similarity to compare the OCR name with registered medicine and generic names, blended with token overlap (85% character TF-IDF cosine similarity and 15% token Jaccard similarity).
4. Rank candidate medicines by their best name/generic-name similarity. If dosage is present and differs from the catalogue entry, apply a 0.78 penalty multiplier and explain the mismatch.
5. Return the best three candidates whose matching score is at least 0.45.

The default thresholds are **0.72** for a strong text suggestion and **0.45** for an uncertain suggestion. Scores below 0.45 produce a no-match result. These are configurable decision thresholds for the text-matching interface, not model probabilities or authenticity confidence.

The field review also flags missing medicine name, batch, manufacturer, manufacturing date, or expiry date; malformed dates; low OCR confidence; and differences against the leading catalogue reference. Suggestions and catalogue references are shown separately from the original values and remain unconfirmed until the user reviews them.

### Workflow

```mermaid
flowchart TD
    A[Medicine label image] --> B[OpenCV preprocessing and OCR]
    B --> C[Extract original label fields]
    C --> D[Normalize medicine name and dosage]
    D --> E[TF-IDF character n-grams]
    E --> F[Cosine similarity against name and generic catalogue entries]
    F --> G[Rank up to 3 possible matches]
    C --> H[Check missing and uncertain fields]
    G --> I[Show original OCR and suggestions for user review]
    H --> I
    I --> J[User edits or confirms values]
    J --> K[Existing rule-based medicine verification]
```

### Limitations and safety

The catalogue is local sample data and may be incomplete or out of date. OCR errors can alter both names and dosage. Similarity indicates textual resemblance only; **a catalogue similarity score is not proof that a physical medicine is genuine**. Verification still uses the existing medicine record checks, and barcode or catalogue matches alone do not authenticate a product. Check concerns with a pharmacist, manufacturer, or regulator.

## Folder structure

```text
mediverify/
├── .env.example
├── .gitignore
├── AUDIT.md
├── LICENSE
├── Procfile
├── app.py
├── config.py
├── requirements.txt
├── README.md
├── database/
│   ├── db.py
│   ├── init_db.py
│   └── seed_medicines.py
├── modules/
│   ├── ocr_module.py
│   ├── info_extractor.py
│   ├── medicine_intelligence.py
│   ├── barcode_module.py
│   ├── verification.py
│   └── ai_predictor.py
├── models/medicine_classifier.pkl
├── reports/                    # Synthetic evaluation outputs
├── uploads/                    # Local only; ignored by Git
├── templates/
├── static/
│   ├── css/style.css
│   └── js/
└── tests/
    ├── test_app.py
    ├── test_medicine_intelligence.py
    └── test_verification.py
```

## Database and local data

SQLite is used through `database/db.py`. The schema contains:

| Table | Purpose |
|---|---|
| `users` | Account names, email addresses, password hashes, and roles |
| `categories` | Sample catalogue categories |
| `medicines` | Sample registered and generic names, batch/manufacturer/date fields, barcodes, and demo status |
| `verifications` | User-scoped submitted checks and their separate rule-based and ML results |
| `fake_reports` | User-submitted reports and admin review status |

`medicine.db` and uploaded files are local data and are excluded by `.gitignore`. The seed script adds 115 illustrative medicine rows across 16 categories using `INSERT OR IGNORE`; it does not overwrite existing catalogue rows. The app creates missing tables on startup and seeds the sample catalogue when either the user or medicine table is empty. `init_db.py` contains a legacy schema migration, so back up an existing database before running initialization or migrations. Do not publish a populated local database or uploaded label images. The project keeps the demonstration model artifact and synthetic evaluation reports; it does not ignore or delete them.

## Installation and running

Run from the project directory in PowerShell. These commands create an environment and preserve an existing `.env`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

For local administrator access, set `MEDIVERIFY_DEMO_ADMIN_PASSWORD` to a unique password in `.env` **before the first seed**. The seed script does not create an administrator when that variable is unset. The included `.env.example` has no usable secret or admin password.
When configured, the initial administrator uses username `admin` and email `admin@mediverify.local`; the configured password is stored as a Werkzeug hash and is never printed by the seeder.

Initialize and seed a new local database, then start the app:

```powershell
python database\init_db.py
python database\seed_medicines.py
python app.py
```

Then open `http://127.0.0.1:5000`.

In local development, a blank `MEDIVERIFY_SECRET_KEY` uses a fixed development-only key. For any network deployment, generate a unique key (for example, `python -c "import secrets; print(secrets.token_hex(32))"`), store it in a secrets manager or private environment, set `FLASK_ENV=production`, and serve the app over HTTPS. Production startup rejects a missing or example-placeholder secret. Production cookies are marked `Secure`.

If you already have a populated database, do not point initialization or seed scripts at it without first taking a backup and reviewing the migration behavior. A fresh database is recommended for a public demo deployment.

### Tesseract setup

The Python package `pytesseract` does not install the Tesseract executable. Install the OCR engine separately:

- **Windows:** Install Tesseract OCR (for example, from the UB Mannheim Windows builds). The default executable path in `config.py` is `C:\Program Files\Tesseract-OCR\tesseract.exe`. Set the `TESSERACT_CMD` environment variable or edit `config.py` if it is installed elsewhere.
- **Ubuntu/Debian:** Run `sudo apt update` and `sudo apt install tesseract-ocr`.

Without Tesseract, uploads still work, but OCR returns an empty result and the app displays a warning. `TESSERACT_CMD` is optional and should be left unset to use the configured default; set it to the executable path when Tesseract is installed elsewhere. Barcode decoding also depends on the platform's zbar runtime; an unavailable decoder returns no barcode rather than crashing the app.

For a separate browser frontend, configure `MEDIVERIFY_CORS_ORIGINS` as a comma-separated allowlist of exact origins (scheme and host). Do not use `*` with authenticated sessions.

### OCR validation status

The generated-image OCR integration test creates a clearly typeset sample label and sends it through the Flask upload API, OpenCV preprocessing, the configured Tesseract executable, field extraction, and Smart Medicine Assistant. Run it with:

```powershell
python -m pytest tests\test_app.py::test_generated_label_upload_runs_ocr_and_intelligence -q
```

The test is skipped when Tesseract is not available. It verifies software integration only; generated text is not representative evidence of OCR performance on medicine packaging. **Validation against a real medicine-label photograph is pending** because no real label image was available during this validation. When one is available, test a clear, legible image through the upload workflow and manually compare every extracted field with the printed label. Do not treat successful OCR or catalogue similarity as proof of authenticity.

## Tests

After installing requirements, run:

```powershell
python -m pytest -q
```

The tests cover page access, upload validation, generated-image OCR integration (when Tesseract is installed), OCR preprocessing and field extraction, medicine intelligence matching and API validation, verification rules, barcode handling, model input validation, history, search, reports, database seed counts, and response time. Pytest uses temporary database, upload, and model paths so it does not overwrite local application data or the project model artifact.

Check Python syntax and the active environment's dependency constraints with:

```powershell
python -m compileall -q app.py config.py database modules tests train_model.py
python -m pip check
```

## Model training and synthetic evaluation

```powershell
python train_model.py
```

This retrains the bundled Random Forest on reproducible synthetic examples and writes:

- `reports/model_metrics.json`
- `reports/classification_report.txt`

The bundled model was serialized with scikit-learn 1.9.0, which is pinned in `requirements.txt` because scikit-learn model files are not guaranteed to be compatible across versions.

### Method and recorded evaluation

The model consumes eight rule/OCR signals: OCR confidence, barcode presence and match, name-match score, batch match, manufacturer match, expiry validity, and expiry match. A Random Forest with 80 trees is trained on deterministic synthetic examples (seed 42). `train_model.py` uses a stratified 75/25 split: 375 synthetic training rows and 125 synthetic test rows.

The included report currently records **98.4% accuracy**, **98.43% weighted precision**, **98.4% weighted recall**, and **98.33% weighted F1** on that synthetic holdout. The test set is highly imbalanced (only one `fake` and three `genuine` examples); the labels are generated from the same illustrative feature-score rules used for training. These numbers measure only agreement with synthetic rules. **They are not real-world medicine or counterfeit-detection accuracy and must not be used to claim model validity.**

## API

All API routes require a logged-in session. Anonymous API requests receive HTTP 401; protected HTML pages redirect to `/login`. Image uploads must be valid supported image files smaller than 10 MB.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/upload` | Validate a label image, run OCR, return extracted fields and image-quality warnings |
| POST | `/api/medicine-intelligence` | Rank catalogue suggestions and describe missing or uncertain OCR fields |
| POST | `/check` or `/api/check` | Compare label details with the database, run AI scoring, and save verification history |
| POST | `/api/scan-barcode` | Decode barcode values and look up registered products |
| GET | `/api/dashboard` | Return totals, result counts, category counts, and recent verifications |
| GET | `/api/history?search=&result=` | Search and filter verification history |
| GET | `/api/verifications/<id>/pdf` | Download the signed-in user's verification report |
| GET | `/api/medicines?search=&category=` | Search the medicine catalogue |
| POST | `/api/medicines` | Add a medicine (admin only) |
| PUT / DELETE | `/api/medicines/<id>` | Edit or remove a medicine (admin only) |
| POST | `/api/report-fake` | Submit a suspicious-medicine report, optionally with an image |
| GET | `/api/reports` | View the user's reports, or all reports as an admin |
| PUT | `/api/reports/<id>` | Update report review status (admin only) |

`/api/medicine-intelligence` accepts JSON such as `{"fields":{"medicine_name":"Amoxcillin 500 mg","batch_number":"MV00000001","manufacturer":"Cipla","mfg_date":"01/2025","expiry_date":"06/2027"},"ocr_confidence":72}`. It returns preserved original values, suggested values, candidate medicine IDs/names/generics and matching scores, explanations, missing and uncertain fields, and pending confirmation status. It requires an authenticated session.

`/check` accepts JSON fields `name`, `batch_number`, `manufacturer`, optional `mfg_date`, `expiry_date`, and optional `ocr_confidence`, `barcode_present`, and `image_path`. Its top-level `status` is the database verification result; `ai_prediction` contains the separate synthetic-model result.

## Screenshots

No screenshot assets are currently included. After starting the app, capture the dashboard, verification/review panel, and history page if screenshots are needed for a presentation. Do not include real patient, customer, or private label data in screenshots.

## Limitations

- OCR depends on label image quality, orientation, lighting, and the separately installed Tesseract executable.
- Validation uses generated OCR fixtures; **real medicine-label photo validation remains pending**. The generated-image test verifies code integration, not real-world OCR quality.
- The catalogue is illustrative sample data; a useful real-world result requires a reliable and current medicine database.
- Barcode scanning requires a readable code and compatible zbar runtime.
- TF-IDF similarity is a text-matching score, not authenticity confidence. Human review and the existing verification rules are still required.
- The classifier is trained and evaluated only on synthetic features; it is not clinically, commercially, or operationally validated.
- A submitted report is pending review and is not automatically treated as a confirmed fake product.

## Future scope

- A mobile application with on-device label capture.
- QR/blockchain-based product tracking and provenance.
- A larger model trained and validated on representative, consented data.
- Integration with an authoritative government drug database API.
