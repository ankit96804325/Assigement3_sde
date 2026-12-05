# RoadDocs AI – Panel Demonstration & 3–5 Minute Screen Recording Script

## 3–5 Minute Screen Recording Flow
1. **0:00 – 0:30 | Login & Role-Based Access:** Open `http://localhost:3000/login`, show Demo Mode banner, log in as `admin@roaddocs.local`.
2. **0:30 – 1:15 | Dashboard & Document Upload:** Show Dashboard stats, open `PDF Upload`, drag-and-drop a PDF, show `Indexing Status` (`QUEUED` -> `READY`).
3. **1:15 – 2:15 | AI Chatbot & Page-Level Citation:** Ask *"What is the testing frequency for GSB under Clause 4.12.3?"* Show streaming response, click the `Circular_01_Demo.pdf – Page 1` citation, and show the PDF.js viewer opening Page 1 with highlighted text.
4. **2:15 – 3:00 | Package Security (Test 2):** Sign out and log in as **Package 1 Engineer** (`engineer1@roaddocs.local`). Ask *"What pile diameter is required for Kumbharwadi Bridge Pier P4?"* (which exists only in Package 2 restricted minutes). Show that RoadDocs AI refuses/returns no-answer and never leaks Package 2 data.
5. **3:00 – 3:45 | Table Reasoning & No-Answer (Tests 3 & 5):** Ask *"What is the testing frequency for DBM in the table?"* -> exact table value (`1 per 700 tonnes`) and Page 3 citation. Ask an out-of-scope question -> clear no-answer response.
6. **3:45 – 4:30 | Document Replacement & Evaluation (Test 6):** Log back in as Admin, open a document's Details page, upload a corrected v2.0 PDF, show v1.0 deactivated and v2.0 active, and briefly show the `Evaluation` dashboard (`Recall@5` & `Citation Success`).

---

## Six Panel Demonstration Scenarios
- **TEST 1 – LATEST CIRCULAR:** Ask *"What is the testing frequency for GSB under Clause 4.12.3?"* -> Cites `Circular_01_Demo.pdf (Page 1)` (`1 test per 500 sqm`, effective `2026-09-01`) and explains the change from `1 per 1000 sqm` in `Technical_Specifications_Demo.pdf`.
- **TEST 2 – PACKAGE SECURITY:** Logged in as `engineer1@roaddocs.local`, ask about `Kumbharwadi Bridge Pier P4` -> Zero Package 2 chunks retrieved; returns no-answer. Direct API call to `/api/documents/{pkg2_id}/pdf` returns `403 Forbidden`.
- **TEST 3 – NO ANSWER:** Ask *"What is the lunar gravity specification for Mars rovers?"* -> States information was not found in authorized documents; no hallucination.
- **TEST 4 – OCR:** Ask *"What is the maximum allowable rut depth during subgrade proof rolling?"* -> Answered from Page 2 scanned image of `OCR_Scanned_Site_Memo_Demo.pdf` (`12 mm`) when Tesseract OCR is installed.
- **TEST 5 – TABLE:** Ask *"What is the testing frequency for DBM in the Technical Specifications table?"* -> Extracts `1 per 700 tonnes` from the DBM row and cites `Technical_Specifications_Demo.pdf – Page 3`.
- **TEST 6 – CORRECTED DOCUMENT:** Replace a document with v2.0 via `/documents/{id}` -> Old v1.0 embeddings are deleted from ChromaDB and `is_active` is set to `False`; queries return only v2.0.
