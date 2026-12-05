# RoadDocs AI – Database Schema

SQLite is configured with `PRAGMA journal_mode=WAL;`, `PRAGMA busy_timeout=15000;`, and `PRAGMA foreign_keys=ON;`.

## Core Tables
1. `users` – User credentials (PBKDF2-HMAC-SHA256 hashes), role (`ADMIN`, `ENGINEER`, `HEAD_OFFICE`), active status.
2. `packages` – Project packages (`Package 1`, `Package 2`, `Package 3`, `ALL` with `is_global=True`).
3. `user_packages` – Many-to-many assignment of engineers to packages.
4. `documents` – Logical document metadata (name, type, package, issue/effective dates, authority rank, `is_active`).
5. `document_versions` – Immutable version records (`version_number`, `file_path`, `status`, `error_message`, `is_active`).
6. `document_pages` – 1-based page records with `raw_text`, `ocr_text`, `is_scanned`, dimensions, `text_blocks_json`, and `tables_json`.
7. `document_chunks` – Deterministic-ID chunks (`doc{d}_v{v}_p{p}_c{i}`) with `clause_number`, `clause_heading`, `chunk_type`, `content`, `table_json`, and `bbox_json`.
8. `document_chunks_fts` – SQLite FTS5 virtual table for fast keyword & clause search.
9. `document_amendments` – Links circular documents to target documents/clauses with `amendment_effective_date`.
10. `conversations` – User chat sessions.
11. `chat_messages` – User and assistant messages with backend-verified `citations_json`.
12. `feedback` – Thumbs-up/down ratings (`1` / `-1`) and comments linked to `chat_messages`.
13. `indexing_jobs` – Persistent job queue (`QUEUED`, `PROCESSING`, `READY`, `FAILED`, `attempts`, `max_retries`, `error_message`).
14. `evaluation_questions` – Benchmark Q&A dataset for Recall@5 and Citation Success evaluation.
15. `audit_logs` – Security & administrative audit trail.
16. `system_settings` – Persisted runtime configuration overrides.
