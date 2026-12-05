import hashlib
import json
import logging
from datetime import date
from pathlib import Path
from typing import List

import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT, settings
from app.core.database import SessionLocal, ensure_fts5_table
from app.core.security import hash_password
from app.models.models import (
    Document,
    DocumentAmendment,
    DocumentVersion,
    EvaluationQuestion,
    IndexingJob,
    Package,
    User,
    UserPackage,
)

logger = logging.getLogger(__name__)

DEMO_PASSWORDS = {
    "admin@roaddocs.local": "Admin@RoadDocs2026",
    "engineer1@roaddocs.local": "Eng1@RoadDocs2026",
    "engineer2@roaddocs.local": "Eng2@RoadDocs2026",
    "headoffice@roaddocs.local": "HeadOffice@RoadDocs2026",
}


def _create_text_pdf(dest: Path, pages_content: List[List[str]]) -> None:
    """Create a multi-page PDF with clean, searchable text using PyMuPDF."""
    doc = fitz.open()
    for page_lines in pages_content:
        page = doc.new_page(width=595, height=842)
        y = 56
        for line in page_lines:
            fontsize = 13 if line.startswith("FICTIONAL") or line.isupper() and len(line) < 60 else 10.5
            page.insert_text((50, y), line, fontsize=fontsize, fontname="helv")
            y += 18 if fontsize > 11 else 15
            if y > 790:
                break
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(dest))
    doc.close()


def _create_table_pdf(dest: Path, title: str, intro_lines: List[str], headers: List[str], rows: List[List[str]], page_num_for_table: int = 2) -> None:
    """Create a PDF with a drawn grid table so pdfplumber extracts exact headers & rows."""
    doc = fitz.open()
    # Page 1: Intro
    p1 = doc.new_page(width=595, height=842)
    y = 60
    p1.insert_text((50, y), title, fontsize=14, fontname="helv")
    y += 28
    for line in intro_lines:
        p1.insert_text((50, y), line, fontsize=10.5, fontname="helv")
        y += 16

    # Additional blank/filler pages if needed before table page
    for _ in range(2, page_num_for_table):
        p_mid = doc.new_page(width=595, height=842)
        p_mid.insert_text((50, 60), f"{title} - General Notes and Scope", fontsize=12, fontname="helv")
        p_mid.insert_text((50, 90), "Refer to the subsequent page for detailed engineering specification tables.", fontsize=10.5, fontname="helv")

    # Table page
    pt = doc.new_page(width=595, height=842)
    pt.insert_text((50, 50), f"{title} - Specification Table", fontsize=12, fontname="helv")

    start_x = 45
    start_y = 85
    col_count = len(headers)
    col_w = 505 / col_count
    row_h = 28

    all_rows = [headers] + rows
    for r_idx, r_vals in enumerate(all_rows):
        y0 = start_y + r_idx * row_h
        y1 = y0 + row_h
        for c_idx, cell in enumerate(r_vals):
            x0 = start_x + c_idx * col_w
            x1 = x0 + col_w
            rect = fitz.Rect(x0, y0, x1, y1)
            pt.draw_rect(rect, color=(0.2, 0.2, 0.2), width=0.8)
            pt.insert_text((x0 + 5, y0 + 17), str(cell)[:28], fontsize=8.5, fontname="helv")

    dest.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(dest))
    doc.close()


def _create_scanned_ocr_pdf(dest: Path) -> None:
    """Create a 2-page PDF where Page 2 is an image-only scanned page for Tesseract OCR testing."""
    doc = fitz.open()
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((50, 60), "FICTIONAL DEMO - SCANNED SITE INSPECTION MEMO", fontsize=13, fontname="helv")
    p1.insert_text((50, 90), "Page 1: Cover Sheet. The signed field inspection report is scanned on Page 2.", fontsize=10.5, fontname="helv")

    # Render Page 2 as a raster image using Pillow
    img = Image.new("RGB", (1200, 1600), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    lines = [
        "FICTIONAL DEMO - SCANNED FIELD INSPECTION REPORT (PAGE 2)",
        "Project: NH-48 Fictional Four-Laning Corridor",
        "Inspection ID: MEMO-OCR-2026-09",
        "",
        "Clause 9.1.4 Embankment Subgrade Proof Rolling:",
        "Before laying the Granular Sub-Base (GSB) layer, the finished",
        "subgrade must undergo proof rolling with a 10-tonne pneumatic",
        "tyre roller. Maximum allowable rut depth during proof rolling",
        "is 12 mm. Any soft spots exceeding 12 mm rutting shall be",
        "excavated to 300 mm depth and recompacted to 98% MDD.",
    ]
    y = 100
    for ln in lines:
        draw.text((80, y), ln, fill=(0, 0, 0), font=font)
        y += 45

    tmp_img = settings.temporary_dir / "ocr_demo_page2.png"
    tmp_img.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(tmp_img))

    p2 = doc.new_page(width=595, height=842)
    p2.insert_image(fitz.Rect(0, 0, 595, 842), filename=str(tmp_img))
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(dest))
    doc.close()


def generate_sample_pdfs() -> dict[str, Path]:
    sample_dir = PROJECT_ROOT / "sample_data"
    sample_dir.mkdir(parents=True, exist_ok=True)

    files = {
        "contract": sample_dir / "Contract_Conditions_Demo.pdf",
        "tech_spec": sample_dir / "Technical_Specifications_Demo.pdf",
        "quality": sample_dir / "Quality_Manual_Demo.pdf",
        "circular_01": sample_dir / "Circular_01_Demo.pdf",
        "circular_02": sample_dir / "Circular_02_Demo.pdf",
        "pkg1_minutes": sample_dir / "Package1_Meeting_Minutes_Demo.pdf",
        "pkg2_minutes": sample_dir / "Package2_Restricted_Minutes_Demo.pdf",
        "ocr_memo": sample_dir / "OCR_Scanned_Site_Memo_Demo.pdf",
        "clauses_addendum": sample_dir / "Numbered_Clauses_Addendum_Demo.pdf",
        "tables_compendium": sample_dir / "Engineering_Tables_Compendium_Demo.pdf",
    }

    _create_text_pdf(
        files["contract"],
        [
            [
                "FICTIONAL DEMO - CONTRACT CONDITIONS (NOT OFFICIAL RODIC DOCUMENT)",
                "Section 1: General Provisions",
                "1.1 Definitions and Interpretation",
                "In this Contract, 'Engineer' means the Project Director appointed by the Employer.",
                "The Defect Liability Period for flexible pavement works shall be 36 months from COD.",
            ],
            [
                "Section 13: Contract Price and Payment",
                "13.3 Interim Payment Certificates",
                "The Engineer shall issue an Interim Payment Certificate within 28 days after receiving",
                "the Contractor's Statement and supporting measurement sheets, subject to 5% retention.",
                "Minimum interim payment certificate value shall be INR 50 Lakhs.",
            ],
            [
                "Section 14: Performance Security and Insurance",
                "14.1 Performance Security",
                "The Contractor shall submit an unconditional Performance Bank Guarantee equal to 5%",
                "of the Accepted Contract Amount within 28 days of receiving the Letter of Acceptance.",
            ],
        ],
    )

    _create_table_pdf(
        files["tech_spec"],
        "FICTIONAL DEMO - TECHNICAL SPECIFICATIONS",
        [
            "4.12.3 Granular Sub-Base (GSB) Compaction and Testing",
            "The Granular Sub-Base (GSB) material shall conform to Grading I or II.",
            "Compaction shall be achieved to a minimum of 98% of Maximum Dry Density (MDD).",
            "Field dry density testing frequency for GSB layer shall be 1 test per 1000 sqm.",
            "5.4.2 Dense Bituminous Macadam (DBM) Temperature",
            "The laying temperature of DBM mix at site shall not be less than 135 degrees Celsius.",
        ],
        headers=["Pavement Layer", "Min Compaction", "Testing Frequency", "Layer Thickness"],
        rows=[
            ["Subgrade", "97% MDD", "1 per 3000 sqm", "500 mm"],
            ["GSB", "98% MDD", "1 per 1000 sqm", "200 mm"],
            ["WMM", "98% MDD", "1 per 1000 sqm", "250 mm"],
            ["DBM", "98% Ref Density", "1 per 700 tonnes", "80 mm"],
            ["BC", "98% Ref Density", "1 per 400 tonnes", "40 mm"],
        ],
        page_num_for_table=3,
    )

    _create_table_pdf(
        files["quality"],
        "FICTIONAL DEMO - QUALITY ASSURANCE MANUAL",
        [
            "6.2.1 Quality Control Laboratory Requirements",
            "Every package contractor shall establish a NABL-calibrated field laboratory.",
            "7.1.2 Bituminous Mix Design Criteria",
            "Marshall Stability and Air Voids must be verified prior to plant production.",
        ],
        headers=["Mix Type", "Min Marshall Stability", "Air Voids (%)", "Bitumen Content (%)"],
        rows=[
            ["DBM Grade I", "9.0 kN", "3.0 - 5.0%", "4.0% min"],
            ["DBM Grade II", "9.0 kN", "3.0 - 5.0%", "4.5% min"],
            ["BC Grade I", "9.0 kN", "3.0 - 5.0%", "5.2% min"],
            ["BC Grade II", "9.0 kN", "3.0 - 5.0%", "5.4% min"],
        ],
        page_num_for_table=2,
    )

    _create_text_pdf(
        files["circular_01"],
        [
            [
                "FICTIONAL DEMO - OFFICIAL CIRCULAR 01",
                "Circular No: CIRC-2026-01 | Issue Date: 2026-08-15 | Effective Date: 2026-09-01",
                "Subject: Amendment to Clause 4.12.3 of Technical Specifications",
                "4.12.3 Amended GSB Compaction and Testing Requirement",
                "With effect from 1 September 2026, Clause 4.12.3 is hereby amended as follows:",
                "The field dry density testing frequency for the Granular Sub-Base (GSB) layer",
                "is revised from 1 test per 1000 sqm to 1 test per 500 sqm using Sand Replacement",
                "or Nuclear Density Gauge, and minimum compaction remains 98% MDD.",
            ]
        ],
    )

    _create_text_pdf(
        files["circular_02"],
        [
            [
                "FICTIONAL DEMO - OFFICIAL CIRCULAR 02",
                "Circular No: CIRC-2026-02 | Issue Date: 2026-10-01 | Effective Date: 2026-10-15",
                "Subject: Amendment to Clause 13.3 of Contract Conditions",
                "13.3 Amended Interim Payment Certificate Timeline",
                "With effect from 15 October 2026, Clause 13.3 is amended so that the Engineer",
                "shall issue Interim Payment Certificates within 21 days (reduced from 28 days)",
                "after receiving the Contractor's complete Statement.",
            ]
        ],
    )

    _create_text_pdf(
        files["pkg1_minutes"],
        [
            [
                "FICTIONAL DEMO - PACKAGE 1 PROGRESS MEETING MINUTES",
                "Package: Package 1 (Km 0+000 to Km 25+000)",
                "2.1 Box Culvert Construction at Km 14+200",
                "M30 grade concrete pouring for Box Culvert at Km 14+200 is scheduled for",
                "next Tuesday. Curing shall be maintained for a minimum of 14 days.",
            ]
        ],
    )

    _create_text_pdf(
        files["pkg2_minutes"],
        [
            [
                "FICTIONAL DEMO - PACKAGE 2 RESTRICTED MEETING MINUTES",
                "Package: Package 2 (Km 25+000 to Km 55+000) - CONFIDENTIAL",
                "3.4 Kumbharwadi Bridge Pier P4 Foundation",
                "Restricted Package 2 directive: Pile cap casting at Kumbharwadi Bridge Pier P4",
                "requires 22-meter bored cast-in-situ piles of 1200 mm diameter due to soft",
                "clay strata encountered at 18m depth. Revised cost estimate is INR 4.8 Crore.",
            ]
        ],
    )

    _create_scanned_ocr_pdf(files["ocr_memo"])

    _create_text_pdf(
        files["clauses_addendum"],
        [
            [
                "FICTIONAL DEMO - NUMBERED CLAUSES ADDENDUM",
                "8.1.1 Road Markings and Thermoplastic Paint",
                "Thermoplastic road markings shall have a minimum dry film thickness of 2.5 mm",
                "and glass beads shall be applied at 250 grams per square meter.",
                "8.2.1 Metal Beam Crash Barriers",
                "W-beam steel crash barriers shall be hot-dip galvanized with minimum zinc coating",
                "of 550 grams per square meter.",
            ],
            [
                "8.3.1 Roadside Plantation and Median Landscaping",
                "Avenue plantation shall be carried out at 10-meter spacing along both sides.",
                "8.4.1 Solar Studs and Reflective Signage",
                "Solar road studs shall be installed at 15-meter intervals on curves and bridges.",
            ],
        ],
    )

    _create_table_pdf(
        files["tables_compendium"],
        "FICTIONAL DEMO - ENGINEERING TABLES COMPENDIUM",
        [
            "9.1 Concrete Mix Proportions and Strength Requirements",
            "All structural concrete shall comply with IS 456 and MORTH Section 1700.",
        ],
        headers=["Concrete Grade", "Min Cement (kg/m3)", "Max W/C Ratio", "28-Day Strength (MPa)"],
        rows=[
            ["M20", "300", "0.55", "20"],
            ["M25", "320", "0.50", "25"],
            ["M30", "350", "0.45", "30"],
            ["M35", "380", "0.42", "35"],
            ["M40", "400", "0.40", "40"],
        ],
        page_num_for_table=2,
    )

    return files


def seed_evaluation_questions(db: Session) -> None:
    if db.query(EvaluationQuestion).count() >= 25:
        return

    questions = [
        ("What is the Defect Liability Period for flexible pavement works?", "Contract_Conditions_Demo.pdf", 1, "ALL", "36 months from COD", "contract"),
        ("What does Clause 1.1 say about the Engineer?", "Contract_Conditions_Demo.pdf", 1, "ALL", "Project Director appointed by the Employer", "clause"),
        ("What is the minimum interim payment certificate value under Clause 13.3?", "Contract_Conditions_Demo.pdf", 2, "ALL", "INR 50 Lakhs", "clause"),
        ("What percentage of Performance Bank Guarantee is required under Clause 14.1?", "Contract_Conditions_Demo.pdf", 2, "ALL", "5% of the Accepted Contract Amount", "clause"),
        ("Within how many days must the Performance Bank Guarantee be submitted?", "Contract_Conditions_Demo.pdf", 2, "ALL", "28 days of receiving the Letter of Acceptance", "contract"),
        ("What is the minimum laying temperature of DBM mix at site under Clause 5.4.2?", "Technical_Specifications_Demo.pdf", 1, "ALL", "135 degrees Celsius", "spec"),
        ("What grading is required for Granular Sub-Base (GSB) material?", "Technical_Specifications_Demo.pdf", 1, "ALL", "Grading I or II", "spec"),
        ("What is the required layer thickness for WMM in the Technical Specifications table?", "Technical_Specifications_Demo.pdf", 3, "ALL", "250 mm", "table"),
        ("What is the testing frequency for DBM in the Technical Specifications table?", "Technical_Specifications_Demo.pdf", 3, "ALL", "1 per 700 tonnes", "table"),
        ("What is the minimum compaction for Subgrade in the Technical Specifications table?", "Technical_Specifications_Demo.pdf", 3, "ALL", "97% MDD", "table"),
        ("What is the layer thickness for BC (Bituminous Concrete) in the table?", "Technical_Specifications_Demo.pdf", 3, "ALL", "40 mm", "table"),
        ("What is the minimum Marshall Stability for DBM Grade I in the Quality Manual?", "Quality_Manual_Demo.pdf", 2, "ALL", "9.0 kN", "table"),
        ("What is the air voids percentage range for BC Grade I in the Quality Manual?", "Quality_Manual_Demo.pdf", 2, "ALL", "3.0 - 5.0%", "table"),
        ("What is the minimum bitumen content for BC Grade II?", "Quality_Manual_Demo.pdf", 2, "ALL", "5.4% min", "table"),
        ("What is the latest amended testing frequency for GSB layer under Clause 4.12.3?", "Circular_01_Demo.pdf", 1, "ALL", "1 test per 500 sqm", "amendment"),
        ("When does Circular 01 amending Clause 4.12.3 take effect?", "Circular_01_Demo.pdf", 1, "ALL", "1 September 2026", "amendment"),
        ("What is the amended timeline for issuing Interim Payment Certificates under Circular 02?", "Circular_02_Demo.pdf", 1, "ALL", "21 days", "amendment"),
        ("When does Circular 02 amending Clause 13.3 take effect?", "Circular_02_Demo.pdf", 1, "ALL", "15 October 2026", "amendment"),
        ("What concrete grade is scheduled for Box Culvert at Km 14+200 in Package 1?", "Package1_Meeting_Minutes_Demo.pdf", 1, "Package 1", "M30 grade concrete", "package"),
        ("How many days of curing is required for the Package 1 Box Culvert?", "Package1_Meeting_Minutes_Demo.pdf", 1, "Package 1", "14 days", "package"),
        ("What pile diameter is required for Kumbharwadi Bridge Pier P4 in Package 2?", "Package2_Restricted_Minutes_Demo.pdf", 1, "Package 2", "1200 mm diameter", "security"),
        ("What is the minimum dry film thickness for thermoplastic road markings under Clause 8.1.1?", "Numbered_Clauses_Addendum_Demo.pdf", 1, "ALL", "2.5 mm", "clause"),
        ("What is the minimum zinc coating for W-beam steel crash barriers under Clause 8.2.1?", "Numbered_Clauses_Addendum_Demo.pdf", 1, "ALL", "550 grams per square meter", "clause"),
        ("At what spacing are solar road studs installed under Clause 8.4.1?", "Numbered_Clauses_Addendum_Demo.pdf", 2, "ALL", "15-meter intervals", "clause"),
        ("What is the minimum cement content for M35 grade concrete in the Engineering Tables Compendium?", "Engineering_Tables_Compendium_Demo.pdf", 2, "ALL", "380", "table"),
        ("What is the maximum water-cement ratio for M40 grade concrete?", "Engineering_Tables_Compendium_Demo.pdf", 2, "ALL", "0.40", "table"),
    ]

    eval_json = []
    for q_text, exp_doc, exp_page, exp_pkg, exp_pass, cat in questions:
        db.add(
            EvaluationQuestion(
                question=q_text,
                expected_document=exp_doc,
                expected_page=exp_page,
                expected_package=exp_pkg,
                expected_passage=exp_pass,
                category=cat,
            )
        )
        eval_json.append(
            {
                "question": q_text,
                "expected_document": exp_doc,
                "expected_page": exp_page,
                "expected_package": exp_pkg,
                "expected_passage": exp_pass,
                "category": cat,
            }
        )

    eval_dir = PROJECT_ROOT / "evaluations"
    eval_dir.mkdir(parents=True, exist_ok=True)
    (eval_dir / "questions.json").write_text(json.dumps(eval_json, indent=2), encoding="utf-8")
    db.commit()


def initialize_system() -> None:
    """Idempotently initialize packages, demo users, sample PDFs, indexing jobs, and evaluation questions."""
    settings.ensure_directories()
    db = SessionLocal()
    try:
        ensure_fts5_table(db)

        # 1. Packages
        pkg_defs = [
            ("ALL", "Project-wide documents accessible to all engineers", True),
            ("Package 1", "Highway Corridor Km 0+000 to Km 25+000", False),
            ("Package 2", "Highway Corridor Km 25+000 to Km 55+000", False),
            ("Package 3", "Highway Corridor Km 55+000 to Km 85+000", False),
        ]
        pkg_map: dict[str, Package] = {}
        for name, desc, is_global in pkg_defs:
            pkg = db.query(Package).filter(Package.name == name).first()
            if not pkg:
                pkg = Package(name=name, description=desc, is_global=is_global)
                db.add(pkg)
                db.flush()
            pkg_map[name] = pkg

        # 2. Demo Users
        user_defs = [
            ("admin@roaddocs.local", "System Administrator", "ADMIN", []),
            ("engineer1@roaddocs.local", "Aarav Sharma (Pkg 1 Engineer)", "ENGINEER", ["Package 1"]),
            ("engineer2@roaddocs.local", "Priya Nair (Pkg 2 Engineer)", "ENGINEER", ["Package 2"]),
            ("headoffice@roaddocs.local", "Rajesh Verma (Head Office)", "HEAD_OFFICE", []),
        ]
        admin_user = None
        for email, full_name, role, pkg_names in user_defs:
            user = db.query(User).filter(User.email == email).first()
            if not user:
                user = User(
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(DEMO_PASSWORDS[email]),
                    role=role,
                    is_active=True,
                )
                db.add(user)
                db.flush()
                for pn in pkg_names:
                    db.add(UserPackage(user_id=user.id, package_id=pkg_map[pn].id))
            if role == "ADMIN":
                admin_user = user

        db.commit()

        # 3. Sample PDFs & Document Records (if no documents exist yet)
        if db.query(Document).count() == 0:
            pdf_files = generate_sample_pdfs()
            doc_specs = [
                ("Contract_Conditions_Demo.pdf", "Contract Conditions", "ALL", date(2026, 1, 10), date(2026, 2, 1), 1, pdf_files["contract"]),
                ("Technical_Specifications_Demo.pdf", "Technical Specifications", "ALL", date(2026, 1, 15), date(2026, 2, 1), 1, pdf_files["tech_spec"]),
                ("Quality_Manual_Demo.pdf", "Quality Manual", "ALL", date(2026, 1, 20), date(2026, 2, 1), 1, pdf_files["quality"]),
                ("Circular_01_Demo.pdf", "Circular", "ALL", date(2026, 8, 15), date(2026, 9, 1), 2, pdf_files["circular_01"]),
                ("Circular_02_Demo.pdf", "Circular", "ALL", date(2026, 10, 1), date(2026, 10, 15), 2, pdf_files["circular_02"]),
                ("Package1_Meeting_Minutes_Demo.pdf", "Minutes of Meeting", "Package 1", date(2026, 9, 10), date(2026, 9, 10), 1, pdf_files["pkg1_minutes"]),
                ("Package2_Restricted_Minutes_Demo.pdf", "Minutes of Meeting", "Package 2", date(2026, 9, 12), date(2026, 9, 12), 1, pdf_files["pkg2_minutes"]),
                ("OCR_Scanned_Site_Memo_Demo.pdf", "Other", "ALL", date(2026, 9, 18), date(2026, 9, 18), 1, pdf_files["ocr_memo"]),
                ("Numbered_Clauses_Addendum_Demo.pdf", "Technical Specifications", "ALL", date(2026, 3, 1), date(2026, 3, 15), 1, pdf_files["clauses_addendum"]),
                ("Engineering_Tables_Compendium_Demo.pdf", "Technical Specifications", "ALL", date(2026, 3, 5), date(2026, 3, 20), 1, pdf_files["tables_compendium"]),
            ]

            created_docs: dict[str, Document] = {}
            for name, dtype, pkg_name, idate, edate, rank, src_path in doc_specs:
                raw_bytes = src_path.read_bytes()
                stored_path = settings.documents_dir / name
                stored_path.write_bytes(raw_bytes)

                doc = Document(
                    name=name,
                    document_type=dtype,
                    description=f"Fictional demo dataset: {name}",
                    package_id=pkg_map[pkg_name].id,
                    issue_date=idate,
                    effective_date=edate,
                    authority_rank=rank,
                    is_active=True,
                    is_demo=True,
                    created_by=admin_user.id if admin_user else None,
                )
                db.add(doc)
                db.flush()
                created_docs[name] = doc

                ver = DocumentVersion(
                    document_id=doc.id,
                    version_number=1,
                    version_label="1.0",
                    file_name=name,
                    file_path=str(stored_path),
                    file_size=len(raw_bytes),
                    file_hash=hashlib.sha256(raw_bytes).hexdigest(),
                    status="QUEUED",
                    is_active=False,
                    uploaded_by=admin_user.id if admin_user else None,
                )
                db.add(ver)
                db.flush()

                db.add(
                    IndexingJob(
                        document_id=doc.id,
                        version_id=ver.id,
                        status="QUEUED",
                        max_retries=settings.WORKER_MAX_RETRIES,
                    )
                )

            # Link Circular 01 -> Technical Specifications Clause 4.12.3
            db.add(
                DocumentAmendment(
                    circular_document_id=created_docs["Circular_01_Demo.pdf"].id,
                    target_document_id=created_docs["Technical_Specifications_Demo.pdf"].id,
                    target_document_name="Technical_Specifications_Demo.pdf",
                    amended_clause_number="4.12.3",
                    amendment_effective_date=date(2026, 9, 1),
                    amendment_description="Revises GSB field dry density testing frequency from 1 per 1000 sqm to 1 per 500 sqm.",
                    supersedes_previous=True,
                )
            )
            # Link Circular 02 -> Contract Conditions Clause 13.3
            db.add(
                DocumentAmendment(
                    circular_document_id=created_docs["Circular_02_Demo.pdf"].id,
                    target_document_id=created_docs["Contract_Conditions_Demo.pdf"].id,
                    target_document_name="Contract_Conditions_Demo.pdf",
                    amended_clause_number="13.3",
                    amendment_effective_date=date(2026, 10, 15),
                    amendment_description="Reduces Interim Payment Certificate issuance timeline from 28 days to 21 days.",
                    supersedes_previous=True,
                )
            )
            db.commit()

        # 4. Evaluation Questions
        seed_evaluation_questions(db)
        logger.info("System initialization complete.")
    finally:
        db.close()
