import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Ensure backend/ is on sys.path when invoked as python -m app.worker.worker
BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.documents.indexing_service import process_document_version
from app.models.models import DocumentVersion, IndexingJob

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [worker] %(message)s",
)
logger = logging.getLogger("roaddocs.worker")

_running = True


def _handle_signal(signum, frame):
    global _running
    logger.info("Received signal %s, shutting down worker gracefully...", signum)
    _running = False


def recover_unfinished_jobs(db: Session) -> int:
    """Reset any jobs left in PROCESSING state (e.g., after a crash/restart) back to QUEUED."""
    stuck_jobs = db.query(IndexingJob).filter(IndexingJob.status == "PROCESSING").all()
    count = 0
    for job in stuck_jobs:
        job.status = "QUEUED"
        job.worker_id = None
        count += 1
        version = db.query(DocumentVersion).filter(DocumentVersion.id == job.version_id).first()
        if version and version.status == "PROCESSING":
            version.status = "QUEUED"
    if count > 0:
        db.commit()
        logger.info("Recovered %d unfinished PROCESSING job(s) back to QUEUED.", count)
    return count


def claim_next_job(db: Session, worker_id: str) -> Optional[IndexingJob]:
    """Claim the oldest QUEUED job safely inside a SQLite transaction."""
    job = (
        db.query(IndexingJob)
        .filter(IndexingJob.status == "QUEUED")
        .order_by(IndexingJob.created_at.asc())
        .first()
    )
    if not job:
        return None

    now = datetime.now(timezone.utc)
    updated = (
        db.query(IndexingJob)
        .filter(IndexingJob.id == job.id, IndexingJob.status == "QUEUED")
        .update(
            {
                "status": "PROCESSING",
                "worker_id": worker_id,
                "attempts": job.attempts + 1,
                "started_at": now,
                "updated_at": now,
            },
            synchronize_session=False,
        )
    )
    if updated == 0:
        db.rollback()
        return None

    version = db.query(DocumentVersion).filter(DocumentVersion.id == job.version_id).first()
    if version:
        version.status = "PROCESSING"
        version.error_message = None

    db.commit()
    db.refresh(job)
    return job


def process_single_job(db: Session, job: IndexingJob) -> bool:
    """Execute an indexing job with retry & failure recording."""
    try:
        process_document_version(db, job.version_id)
        job.status = "READY"
        job.error_message = None
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        return True
    except Exception as exc:
        db.rollback()
        err_msg = str(exc)
        logger.exception("Indexing job %s (version_id=%s) failed: %s", job.id, job.version_id, err_msg)

        job_row = db.query(IndexingJob).filter(IndexingJob.id == job.id).first()
        version = db.query(DocumentVersion).filter(DocumentVersion.id == job.version_id).first()

        if job_row:
            if job_row.attempts < job_row.max_retries:
                job_row.status = "QUEUED"
                job_row.error_message = f"Attempt {job_row.attempts} failed: {err_msg}"
                if version:
                    version.status = "QUEUED"
                    version.error_message = job_row.error_message
            else:
                job_row.status = "FAILED"
                job_row.error_message = err_msg
                job_row.finished_at = datetime.now(timezone.utc)
                if version:
                    version.status = "FAILED"
                    version.error_message = err_msg
                    # Do NOT activate failed version; previous active version remains intact!
            db.commit()
        return False


def run_worker_loop() -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    worker_id = f"worker-{os.getpid()}"
    logger.info("Starting RoadDocs AI background worker (%s)...", worker_id)

    db = SessionLocal()
    try:
        recover_unfinished_jobs(db)
    finally:
        db.close()

    while _running:
        db = SessionLocal()
        try:
            job = claim_next_job(db, worker_id)
            if job:
                logger.info("Claimed job %s for version_id=%s (attempt %s)", job.id, job.version_id, job.attempts)
                process_single_job(db, job)
                continue
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
        finally:
            db.close()

        time.sleep(settings.WORKER_POLL_INTERVAL_SECONDS)

    logger.info("RoadDocs AI background worker stopped.")


if __name__ == "__main__":
    run_worker_loop()
