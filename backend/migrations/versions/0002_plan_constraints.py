"""Require valid membership plan pricing and durations."""

from alembic import op

revision = "0002_plan_constraints"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("membership_plans") as batch:
        batch.create_check_constraint("ck_plan_days", "days > 0")
        batch.create_check_constraint("ck_plan_price", "price >= 0")


def downgrade():
    with op.batch_alter_table("membership_plans") as batch:
        batch.drop_constraint("ck_plan_price", type_="check")
        batch.drop_constraint("ck_plan_days", type_="check")
