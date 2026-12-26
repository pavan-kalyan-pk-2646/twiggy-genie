"""Favourite restaurants and recent searches, each belonging to one customer. New tables only.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('favourite_restaurants', sa.Column('user_id', sa.UUID(), nullable=False), sa.Column('restaurant_id', sa.UUID(), nullable=False),
                    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
                    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'), sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], ondelete='CASCADE'),
                    sa.PrimaryKeyConstraint('user_id', 'restaurant_id'))
    op.create_table('recent_searches', sa.Column('user_id', sa.UUID(), nullable=False), sa.Column('text', sa.String(length=80), nullable=False),
                    sa.Column('searched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
                    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'), sa.PrimaryKeyConstraint('user_id', 'text'))


def downgrade() -> None:
    op.drop_table('recent_searches')
    op.drop_table('favourite_restaurants')
