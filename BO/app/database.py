from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy.pool import QueuePool
from app.config import get_settings
import logging

settings = get_settings()
logger = logging.getLogger(__name__)

# Pool is sized per process. Every uvicorn and celery process opens its own
# pool, so the ceiling is (processes x (pool_size + max_overflow)) and it must
# stay below the Postgres max_connections limit.
engine = create_engine(
    settings.DATABASE_URL,
    poolclass=QueuePool,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_pre_ping=True,  # Verify connections before using
    pool_recycle=3600,  # Recycle connections after 1 hour
    pool_timeout=settings.DB_POOL_TIMEOUT,
    echo=False,  # Set to True for SQL debugging in development
    connect_args={
        "connect_timeout": 5,
        "application_name": "ai_calling_backend",
    },
)

# Optimize connection pool for high concurrency
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_conn, connection_record):
    """Set PostgreSQL connection settings for performance."""
    if 'postgresql' in str(engine.url):
        with dbapi_conn.cursor() as cursor:
            # Set statement timeout (prevent long-running queries)
            cursor.execute(f"SET statement_timeout = '{settings.DB_STATEMENT_TIMEOUT}'")
            # Optimize for read-heavy workloads
            cursor.execute("SET work_mem = '16MB'")
            cursor.execute("SET maintenance_work_mem = '256MB'")
            cursor.execute("SET effective_cache_size = '4GB'")
            cursor.execute("SET random_page_cost = 1.1")  # For SSD storage

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False,  # Prevent lazy loading issues
)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
