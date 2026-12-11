"""market_quotes 扩展: 量价字段 (M4 数据补齐)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11

dv_ratio 列已存在 (0001 预留), 自 0004 起由分红明细自算 TTM 股息率填充 (%).
"""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_NEW_COLUMNS = ("open", "high", "low", "volume", "amount", "turnover_rate")


def upgrade() -> None:
    for col in _NEW_COLUMNS:
        op.add_column("market_quotes", sa.Column(col, sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("market_quotes") as batch:
        for col in _NEW_COLUMNS:
            batch.drop_column(col)