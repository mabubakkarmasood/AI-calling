from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy.pool import QueuePool
from app.config import get_settings
import logging

settings = get_settings()
logger = logging.getLogger(__name__)

# Production-ready connection pool settings for high concurrency
# pool_size: number of connections to maintain persistently
# max_overflow: additional connections that can be created on demand
# pool_timeout: seconds to wait before giving up on getting a connection
# pool_recycle: seconds before recycling a connection (prevent stale connections)
engine = create_engine(
    settings.DATABASE_URL,
    poolclass=QueuePool,
    pool_size=50,  # Increased from 20 for high concurrency
    max_overflow=100,  # Increased from 10 - allows up to 150 total connections
    pool_pre_ping=True,  # Verify connections before using
    pool_recycle=3600,  # Recycle connections after 1 hour
    pool_timeout=30,  # Wait up to 30 seconds for a connection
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
            cursor.execute("SET statement_timeout = '30s'")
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
