"""initial schema: stocks/watchlist/financial_items/market_quotes/business_segments/fetch_log

Revision ID: 0001
Revises:
Create Date: 2026-12-08
"""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stocks",
        sa.Column("code", sa.String(10), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False, server_default=""),
        sa.Column("industry", sa.String(64), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "watchlist",
        sa.Column("code", sa.String(10), primary_key=True),
        sa.Column("added_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "financial_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(10), nullable=False),
        sa.Column("period", sa.String(10), nullable=False),
        sa.Column("statement_type", sa.String(20), nullable=False),
        sa.Column("item_name", sa.String(128), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="akshare"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("code", "period", "statement_type", "item_name", name="uq_financial_item"),
    )
    op.create_index("ix_financial_items_code", "financial_items", ["code"])
    op.create_table(
        "market_quotes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(10), nullable=False),
        sa.Column("trade_date", sa.String(10), nullable=False),
        sa.Column("close", sa.Float(), nullable=True),
        sa.Column("pe", sa.Float(), nullable=True),
        sa.Column("pe_ttm", sa.Float(), nullable=True),
        sa.Column("pb", sa.Float(), nullable=True),
        sa.Column("dv_ratio", sa.Float(), nullable=True),
        sa.Column("total_mv", sa.Float(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="akshare"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("code", "trade_date", name="uq_market_quote"),
    )
    op.create_index("ix_market_quotes_code", "market_quotes", ["code"])
    op.create_table(
        "business_segments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(10), nullable=False),
        sa.Column("period", sa.String(10), nullable=False),
        sa.Column("classify_type", sa.String(32), nullable=False),
        sa.Column("segment_name", sa.String(128), nullable=False),
        sa.Column("revenue", sa.Float(), nullable=True),
        sa.Column("revenue_ratio", sa.Float(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="akshare"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("code", "period", "classify_type", "segment_name", name="uq_business_segment"),
    )
    op.create_index("ix_business_segments_code", "business_segments", ["code"])
    op.create_table(
        "fetch_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(10), nullable=False),
        sa.Column("data_type", sa.String(20), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("rows_added", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_fetch_log_code", "fetch_log", ["code"])


def downgrade() -> None:
    op.drop_table("fetch_log")
    op.drop_table("business_segments")
    op.drop_table("market_quotes")
    op.drop_table("financial_items")
    op.drop_table("watchlist")
    op.drop_table("stocks")