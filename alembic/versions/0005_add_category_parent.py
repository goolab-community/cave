"""add category parent

Categories become a tree: names are no longer unique across all Categories, only
among siblings and along a branch, which the API enforces.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# SQLite leaves these constraints unnamed; name them so batch mode can find them.
NAMING = {
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}


def upgrade() -> None:
    with op.batch_alter_table("categories", naming_convention=NAMING) as batch_op:
        batch_op.drop_constraint("uq_categories_name", type_="unique")
        batch_op.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f("ix_categories_parent_id"), ["parent_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_categories_parent_id_categories", "categories", ["parent_id"], ["id"]
        )


def downgrade() -> None:
    # Fails if two Categories share a name, which the tree allows.
    with op.batch_alter_table("categories", naming_convention=NAMING) as batch_op:
        batch_op.drop_constraint("fk_categories_parent_id_categories", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_categories_parent_id"))
        batch_op.drop_column("parent_id")
        batch_op.create_unique_constraint("uq_categories_name", ["name"])
