# RoadDocs AI – API Documentation

Interactive OpenAPI/Swagger documentation is available at `http://localhost:8000/docs`.

## Authentication
- `POST /api/auth/login` – Authenticate with email & password; returns JWT & sets HTTP-only cookie.
- `POST /api/auth/logout` – Clear auth cookie and record audit log.
- `GET /api/auth/me` – Return current authenticated user and assigned packages.

## Documents & PDFs
- `POST /api/documents/upload` – (Admin) Upload PDF with metadata & optional circular amendment fields.
- `GET /api/documents` – List authorized documents with search, type, package, and status filters.
- `GET /api/documents/{id}` – Get document details, versions, and amendments (enforces package access).
- `PUT /api/documents/{id}` – (Admin) Update document metadata.
- `POST /api/documents/{id}/replace` – (Admin) Upload corrected PDF version (staged until indexed).
- `GET /api/documents/{id}/status` – Get latest version indexing status.
- `DELETE /api/documents/{id}` – (Admin) Deactivate document and remove from active search index.
- `GET /api/documents/{id}/pdf` – Stream PDF bytes (enforces package authorization).
- `GET /api/documents/{id}/pages/{page}` – Get extracted text, OCR text, tables, and bounding boxes for a page.
- `GET /api/documents/jobs/list` – (Admin) List background indexing jobs.
- `POST /api/documents/jobs/{job_id}/retry` – (Admin) Retry a failed indexing job.

## Chat & Feedback
- `POST /api/chat` – Submit question (`stream: true` for SSE streaming, `stream: false` for JSON).
- `GET /api/chat/conversations` – List user's conversations.
- `GET /api/chat/conversations/{id}` – Get conversation messages and citations.
- `DELETE /api/chat/conversations/{id}` – Delete a conversation.
- `POST /api/chat/feedback` – Submit thumbs-up/down and optional comment.

## Admin & Evaluation
- `GET /api/admin/dashboard` – Analytics summary (questions, feedback, doc stats, top cited docs).
- `GET /api/admin/feedback` – List feedback records.
- `GET /api/admin/users` / `POST /api/admin/users` – List and create users.
- `POST /api/admin/packages/assign` – Assign packages to an engineer.
- `GET /api/admin/evaluation` / `POST /api/admin/evaluation/run` – View and run 26-question evaluation.
- `GET /api/admin/settings` / `PUT /api/admin/settings` – View and update LLM/Variant settings.
