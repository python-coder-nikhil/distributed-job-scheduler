"""phase 6: delayed retries, dead-letter queue, cooperative cancel

Revision ID: p6reliability
Revises: 4315a9b0403e
Create Date: 2026-12-29

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'p6reliability'
down_revision: Union[str, None] = '4315a9b0403e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'outbox_events',
        sa.Column('available_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        'job_executions',
        sa.Column(
            'cancel_requested',
            sa.Boolean(),
            nullable=False,
            server_default='false',
        ),
    )


def downgrade() -> None:
    op.drop_column('job_executions', 'cancel_requested')
    op.drop_column('outbox_events', 'available_at')
