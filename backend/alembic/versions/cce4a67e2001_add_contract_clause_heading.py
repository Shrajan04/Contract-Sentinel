"""add contract clause heading

Revision ID: cce4a67e2001
Revises: 3f9dc063effa
Create Date: 2026-12-25 22:01:47.280275

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'cce4a67e2001'
down_revision: Union[str, Sequence[str], None] = '3f9dc063effa'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('contract_clauses', sa.Column('heading', sa.String(length=500), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('contract_clauses', 'heading')
