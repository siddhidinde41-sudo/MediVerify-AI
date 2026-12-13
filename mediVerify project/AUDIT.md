# MediVerify Audit Report

## Audit scope
Audited `app.py`, database modules, verification and ML modules, OCR/barcode modules, templates, static assets, tests, README, and configuration.

## Findings addressed

The audited implementation now uses a production secret guard, user-scoped history and reports, isolated pytest data paths, explicit expiry and barcode mismatch checks, separate rule-based and ML results, administrator report review, PDF exports, and expanded OCR field warnings. The local `.venv` is stale and must not be published.

## Improvements completed in this pass
- Environment-based database, upload, Tesseract, and secret configuration.
- Secure session cookie settings.
- User-scoped history and dashboard activity.
- Administrator-only report status updates.
- Explicit expired status and missing-field risk reasons.
- Generic-name matching, manufacturer matching, barcode mismatch, and explainable risk scoring.
- Reproducible synthetic ML training/evaluation script and reports.
- CSRF token protection for state-changing web/API requests.
- Isolated temporary SQLite and upload paths for pytest runs.
- User-scoped PDF verification report downloads.
- Environment loading and deployment dependencies.

## Final validation

- Full pytest suite: **53 passed** in a clean virtual environment installed from `requirements.txt`.
- Clean dependency install and `pip check`: passed. The bundled model loaded with 8 input features under the pinned scikit-learn 1.9.0 and NumPy below 2.5.
- Python compilation: `python -m compileall -q app.py config.py database modules tests train_model.py` passed.
- Flask startup: a local server using temporary database and upload paths started; `GET /login` returned HTTP 200.
- Registration, login, signed-in dashboard API, and anonymous API denial were verified against an isolated database.
- The global Python environment also ran all 53 tests; it emitted two upstream pytesseract `pkgutil.find_loader` deprecation warnings. The clean requirements environment emitted no warnings.
- The prior 324-warning run was traced primarily to joblib deserializing the saved model under NumPy 2.5. `requirements.txt` now caps NumPy below 2.5 and pins scikit-learn 1.9.0 to the model's serialization version; loading the model with deprecations treated as errors passed in the clean environment.
- The local populated SQLite database and upload folder are excluded by `.gitignore`; no `.env` file was present. This workspace has no Git repository, so tracked/staged status could not be inspected.

## Remaining limitations

- No real-world OCR or counterfeit dataset is included; deployment validation depends on the target platform and Tesseract/zbar system packages.
- Real medicine-label photo validation is pending. Generated-image tests only verify application integration.
- Real-world OCR, barcode, and counterfeit accuracy cannot be established from this sample catalogue or synthetic model.
- The sample database, local uploads, and stale virtual environment are machine-local and must not be staged for publication.
