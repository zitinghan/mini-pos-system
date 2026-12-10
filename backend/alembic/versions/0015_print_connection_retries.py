"""Persist retry scheduling for print jobs that could not connect."""
from alembic import op
import sqlalchemy as sa

revision = '0015_print_connection_retries'
down_revision = '0014_daily_order_numbers'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('print_jobs', sa.Column('connect_retries', sa.Integer(), server_default='0', nullable=False))
    op.add_column('print_jobs', sa.Column('retry_at', sa.String(), nullable=True))


def downgrade():
    raise RuntimeError('Destructive downgrade disabled; restore a verified backup instead')
