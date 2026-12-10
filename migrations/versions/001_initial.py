"""Initial prototype schema with foreign keys and controlled stock records."""
from alembic import op
from backend.models import Base
revision='001_initial'
down_revision=None
branch_labels=None
depends_on=None
def upgrade(): Base.metadata.create_all(op.get_bind())
def downgrade(): Base.metadata.drop_all(op.get_bind())
