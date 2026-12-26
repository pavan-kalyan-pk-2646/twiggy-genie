"""tool_runs: one line per tool execution, for the dashboard. No customer id, no arguments. Additive.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('tool_runs',
                    sa.Column('id', sa.BigInteger(), sa.Identity(), nullable=False),
                    sa.Column('source', sa.String(length=8), nullable=False), sa.Column('tool', sa.String(length=40), nullable=False),
                    sa.Column('ok', sa.Boolean(), nullable=False), sa.Column('error_code', sa.String(length=40), nullable=True),
                    sa.Column('ms', sa.Integer(), nullable=False),
                    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
                    sa.CheckConstraint("source IN ('mcp', 'agent')", name='ck_tool_run_source'), sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_tool_runs_created_at', 'tool_runs', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_tool_runs_created_at', table_name='tool_runs')
    op.drop_table('tool_runs')
