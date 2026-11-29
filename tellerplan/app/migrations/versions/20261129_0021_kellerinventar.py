"""Kellerinventar

Revision: 0021
Vorgänger: 0020
Erstellt: 2026-11-29

Regale (`storage_shelf`), Kisten (`storage_box`, wahlweise einem Regal zugeordnet) und
Gegenstände (`storage_item`, in genau einer Kiste oder direkt in einem Regal, wahlweise
in einer Unterbox). Neue Tabellen, bestehende Daten ändern sich nicht.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "storage_shelf",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "storage_box",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("shelf_id", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(["shelf_id"], ["storage_shelf.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(op.f("ix_storage_box_shelf_id"), "storage_box", ["shelf_id"], unique=False)
    op.create_table(
        "storage_item",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("box_id", sa.String(length=100), nullable=True),
        sa.Column("shelf_id", sa.String(length=100), nullable=True),
        sa.Column("parent_id", sa.String(length=100), nullable=True),
        sa.Column("link", sa.String(length=1000), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("important", sa.Boolean(), nullable=False),
        sa.Column("needs_check", sa.Boolean(), nullable=False),
        sa.Column("photo", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("quantity >= 1", name="ck_storage_item_quantity"),
        sa.CheckConstraint(
            "(box_id IS NULL) <> (shelf_id IS NULL)", name="ck_storage_item_one_place"
        ),
        sa.ForeignKeyConstraint(["box_id"], ["storage_box.id"]),
        sa.ForeignKeyConstraint(["parent_id"], ["storage_item.id"]),
        sa.ForeignKeyConstraint(["shelf_id"], ["storage_shelf.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("box_id", "shelf_id", "parent_id"):
        op.create_index(op.f(f"ix_storage_item_{column}"), "storage_item", [column], unique=False)


def downgrade() -> None:
    for column in ("box_id", "shelf_id", "parent_id"):
        op.drop_index(op.f(f"ix_storage_item_{column}"), table_name="storage_item")
    op.drop_table("storage_item")
    op.drop_index(op.f("ix_storage_box_shelf_id"), table_name="storage_box")
    op.drop_table("storage_box")
    op.drop_table("storage_shelf")
