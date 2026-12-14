"""report_filings: 财报原件公告元数据 (财报原件模块)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-14

PDF 原件不入库, 缓存于 data/reports/{code}/; 本表仅存公告元数据与缓存状态.
"""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "report_filings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(10), nullable=False, index=True),
        sa.Column("announcement_id", sa.String(32), nullable=False),
        sa.Column("report_type", sa.String(16), nullable=False),
        sa.Column("period", sa.String(10), nullable=False),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("announce_date", sa.String(10), nullable=False),
        sa.Column("detail_url", sa.String(512), nullable=False),
        sa.Column("pdf_url", sa.String(512), nullable=False),
        sa.Column("local_path", sa.String(256), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("downloaded_at", sa.DateTime(), nullable=True),
        sa.Column("source", sa.String(16), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("code", "announcement_id", name="uq_report_filing"),
    )


def downgrade() -> None:
    op.drop_table("report_filings")