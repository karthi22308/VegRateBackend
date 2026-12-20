"""Seed roles and store settings.

Revision ID: 20261215_0002
Revises: 20261215_0001
"""
from pathlib import Path
import re
from alembic import op

revision = "20261215_0002"
down_revision = "20261215_0001"
branch_labels = None
depends_on = None


def _execute_sql_file(filename: str) -> None:
    backend_root = Path(__file__).resolve().parents[2]
    sql_path = backend_root / "database" / filename
    contents = re.sub(r"/\*.*?\*/", "", sql_path.read_text(encoding="utf-8"), flags=re.DOTALL)
    contents = re.sub(r"(?m)^\s*--.*$", "", contents)
    contents = re.sub(r"(?im)^\s*SET\s+NOCOUNT\s+ON\s*;?\s*$", "", contents)
    if contents.strip():
        op.get_bind().exec_driver_sql(contents)


def upgrade():
    _execute_sql_file("03_seed_roles.sql")
    _execute_sql_file("04_seed_store_settings.sql")


def downgrade():
    op.execute("DELETE FROM dbo.StoreSettings")
    op.execute("DELETE FROM dbo.Roles")
