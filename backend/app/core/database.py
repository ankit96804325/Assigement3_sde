from contextlib import contextmanager
from typing import Generator
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base, Session

from app.core.config import settings

Base = declarative_base()

def _make_engine(db_url: str | None = None):
    url = db_url or settings.resolved_database_url
    connect_args = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    eng = create_engine(url, connect_args=connect_args, pool_pre_ping=True)

    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA busy_timeout=15000;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

    return eng


engine = _make_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_fts5_available(db: Session) -> bool:
    """Check whether SQLite FTS5 is compiled and usable."""
    try:
        db.execute(text("CREATE VIRTUAL TABLE IF NOT EXISTS _fts5_probe USING fts5(content);"))
        db.execute(text("DROP TABLE IF EXISTS _fts5_probe;"))
        db.commit()
        return True
    except Exception:
        db.rollback()
        return False


def ensure_fts5_table(db: Session) -> bool:
    """Create the FTS5 index table for document chunks if FTS5 is available."""
    if not check_fts5_available(db):
        return False
    try:
        db.execute(
            text(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    document_id UNINDEXED,
                    version_id UNINDEXED,
                    package_id UNINDEXED,
                    clause_number,
                    clause_heading,
                    content
                );
                """
            )
        )
        db.commit()
        return True
    except Exception:
        db.rollback()
        return False
