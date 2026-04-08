"""Add agent_name column to tenants table."""
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()
url = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/ai_calling")
# Handle sqlalchemy-style URL
if "+" in url:
    url = url.replace("postgresql+psycopg2://", "postgresql://")

conn = psycopg2.connect(url)
conn.autocommit = True
cur = conn.cursor()
cur.execute("""
    ALTER TABLE tenants
    ADD COLUMN IF NOT EXISTS agent_name VARCHAR(100) NULL;
""")
print("Added agent_name column to tenants")
cur.close()
conn.close()
