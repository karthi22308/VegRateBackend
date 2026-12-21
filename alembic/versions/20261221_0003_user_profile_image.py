"""Add an optional user profile image URL.

Revision ID: 20261221_0003
Revises: 20261215_0002
"""
from alembic import op

revision = "20261221_0003"
down_revision = "20261215_0002"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    IF COL_LENGTH('dbo.Users', 'ProfileImageUrl') IS NULL
        ALTER TABLE dbo.Users ADD ProfileImageUrl NVARCHAR(2048) NULL;
    """)


def downgrade():
    # This field is in the current baseline; retain it to avoid discarding data.
    pass
