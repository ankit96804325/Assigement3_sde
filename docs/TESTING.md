# RoadDocs AI – Testing Guide

## 1. Backend Automated Tests (Pytest)
The Pytest suite (`backend/tests/test_roaddocs.py`) uses a deterministic `mock` LLM provider so no paid API keys are required.
```bat
.venv\Scripts\python.exe -m pytest backend\tests -v
```
Covered test scenarios:
- PDF text extraction & 1-based page-number preservation
- Scanned PDF detection, Tesseract OCR mocking, and missing-Tesseract error handling
- `pdfplumber` table extraction & header-preserving table chunks
- Duplicate-safe deterministic chunk indexing
- Package-based authorization & restricted passage exclusion
- Unauthorized PDF download/view (`403 Forbidden`)
- Amendment resolution (latest circular wins)
- Assignment Variants A, B, C, and D
- No-answer grounding guard
- Document replacement & old-version exclusion
- Follow-up question handling
- Background worker crash recovery

## 2. Frontend E2E Tests (Playwright)
Ensure the application is running via `start.bat`, then run:
```bat
cd frontend
npx playwright test
```
