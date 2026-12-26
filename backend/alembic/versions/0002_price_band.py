"""restaurants.price_band: the 1 to 4 scale published by the challenge dataset. Additive: nothing existing changes.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('restaurants', sa.Column('price_band', sa.Integer(), nullable=True))
    op.create_check_constraint('ck_price_band', 'restaurants', 'price_band BETWEEN 1 AND 4')


def downgrade() -> None:
    op.drop_constraint('ck_price_band', 'restaurants', type_='check')
    op.drop_column('restaurants', 'price_band')
