"""market_pe: 全 A 市场市盈率 (巨潮行业市盈率聚合, 总览页 v1.15.0)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22

每交易日一行, 含银行/剔除银行双口径加权静态 PE; 历史月采样回填 + 每日增量.
"""

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market_pe",
        sa.Column("date", sa.String(10), primary_key=True),
        sa.Column("pe_all", sa.Float(), nullable=True),
        sa.Column("pe_ex_bank", sa.Float(), nullable=True),
        sa.Column("n_all", sa.Integer(), nullable=True),
        sa.Column("n_ex_bank", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(16), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("market_pe")