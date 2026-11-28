"""Initial schema. Uses the application's SQLAlchemy metadata as the canonical schema."""
from alembic import op
from school_app.database import Base
from school_app import models  # noqa: F401

revision = "20261128_0001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    Base.metadata.create_all(bind=op.get_bind())

def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
