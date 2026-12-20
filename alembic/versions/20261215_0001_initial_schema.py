"""Create initial iFresh schema.

Revision ID: 20261215_0001
Revises: None
"""
from pathlib import Path
import re
from alembic import op

revision = "20261215_0001"
down_revision = None
branch_labels = None
depends_on = None


def _execute_sql_file(relative_path: str) -> None:
    backend_root = Path(__file__).resolve().parents[2]
    sql_path = backend_root / "database" / relative_path
    contents = re.sub(
        r"/\*.*?\*/",
        "",
        sql_path.read_text(encoding="utf-8"),
        flags=re.DOTALL,
    )
    contents = re.sub(r"(?m)^\s*--.*$", "", contents)
    if contents.strip():
        op.get_bind().exec_driver_sql(contents)


def upgrade():
    _execute_sql_file("01_create_schema.sql")
    _execute_sql_file("02_create_indexes.sql")


def downgrade():
    op.execute("""
    DECLARE @table_name NVARCHAR(128);
    DECLARE table_cursor CURSOR FOR
    SELECT name FROM sys.tables WHERE is_ms_shipped = 0;
    OPEN table_cursor;
    FETCH NEXT FROM table_cursor INTO @table_name;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        DECLARE @sql NVARCHAR(MAX) = N'DROP TABLE dbo.' + QUOTENAME(@table_name);
        EXEC(@sql);
        FETCH NEXT FROM table_cursor INTO @table_name;
    END;
    CLOSE table_cursor;
    DEALLOCATE table_cursor;
    """)
