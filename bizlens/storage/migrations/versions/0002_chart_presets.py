"""chart_presets: 图表模板与工作台布局 (FR-16)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chart_presets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("type", sa.String(16), nullable=False, server_default="chart"),
        sa.Column("config", sa.Text(), nullable=False),
        sa.Column("builtin", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("name", "type", name="uq_chart_preset"),
    )


def downgrade() -> None:
    op.drop_table("chart_presets")