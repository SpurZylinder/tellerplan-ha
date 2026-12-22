"""Springform am Rezept

Revision: 0022
Vorgänger: 0021
Erstellt: 2026-12-22

`recipe.springform_cm` hält den Durchmesser der Springform, für die die Zutatenmengen
gelten (leer = keine Springform oder unbekannt). `recipe.springform_source_cm` merkt sich
die Form der Quelle vor dem ersten Umrechnen, damit die Kochen-Seite darauf hinweist.
Bestehende Rezepte bleiben ohne Form.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("recipe", schema=None) as batch_op:
        batch_op.add_column(sa.Column("springform_cm", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("springform_source_cm", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("recipe", schema=None) as batch_op:
        batch_op.drop_column("springform_source_cm")
        batch_op.drop_column("springform_cm")
