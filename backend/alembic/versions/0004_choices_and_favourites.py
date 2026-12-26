"""Dish choices (size, extras), favourites and recently viewed dishes. Adds columns and tables; existing rows keep their values.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('dishes', sa.Column('options', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('cart_items', sa.Column('options', postgresql.ARRAY(sa.String(length=60)), server_default='{}', nullable=False))
    op.add_column('cart_items', sa.Column('options_key', sa.String(length=400), server_default='', nullable=False))
    op.add_column('order_items', sa.Column('options', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    # The same dish can now sit in a cart twice, once per set of choices. Every existing row has the empty key, so none can clash.
    op.drop_constraint('uq_cart_dish', 'cart_items', type_='unique')
    op.create_unique_constraint('uq_cart_dish', 'cart_items', ['cart_id', 'dish_id', 'options_key'])
    for name, extra in (('favourites', 'created_at'), ('dish_views', 'viewed_at')):
        op.create_table(name, sa.Column('user_id', sa.UUID(), nullable=False), sa.Column('dish_id', sa.UUID(), nullable=False),
                        sa.Column(extra, sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
                        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'), sa.ForeignKeyConstraint(['dish_id'], ['dishes.id'], ondelete='CASCADE'),
                        sa.PrimaryKeyConstraint('user_id', 'dish_id'))


def downgrade() -> None:
    op.drop_table('dish_views')
    op.drop_table('favourites')
    op.drop_constraint('uq_cart_dish', 'cart_items', type_='unique')
    op.create_unique_constraint('uq_cart_dish', 'cart_items', ['cart_id', 'dish_id'])
    op.drop_column('order_items', 'options')
    op.drop_column('cart_items', 'options_key')
    op.drop_column('cart_items', 'options')
    op.drop_column('dishes', 'options')
