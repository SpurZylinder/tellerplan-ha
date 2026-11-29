"""Kellerinventar: Regale, Kisten und Gegenstände.

Ein Regal hat mehrere Kisten; eine Kiste muss keinem Regal zugeordnet sein. Ein
Gegenstand liegt in genau einer Kiste oder direkt in einem Regal (z. B. Vorrat).
Unterboxen sind normale Gegenstände, in denen andere liegen (`parent_id`).

Die IDs von Regalen und Kisten (`k01` …) sind Text und stabil, denn sie stehen auf
gedruckten QR-Etiketten. Auch Gegenstände behalten ihre ID aus dem Export
(`k01-kuehlakkus`), damit ein erneuter Import sie wiederfindet.
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from db import Base

ID_LENGTH = 100


class StorageShelf(Base):
    __tablename__ = "storage_shelf"

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    location: Mapped[str] = mapped_column(String(200), default="")


class StorageBox(Base):
    __tablename__ = "storage_box"

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    # Leer = keinem Regal zugeordnet
    shelf_id: Mapped[str | None] = mapped_column(ForeignKey("storage_shelf.id"), index=True)


class StorageItem(Base):
    __tablename__ = "storage_item"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_storage_item_quantity"),
        CheckConstraint("(box_id IS NULL) <> (shelf_id IS NULL)", name="ck_storage_item_one_place"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    # Stückzahl; im Regal als Vorrat immer Packungen
    quantity: Mapped[int] = mapped_column(default=1)
    box_id: Mapped[str | None] = mapped_column(ForeignKey("storage_box.id"), index=True)
    shelf_id: Mapped[str | None] = mapped_column(ForeignKey("storage_shelf.id"), index=True)
    # Leer = direkt in der Kiste bzw. im Regal; sonst die Unterbox, in der er liegt
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("storage_item.id"), index=True)
    link: Mapped[str] = mapped_column(String(1000), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    important: Mapped[bool] = mapped_column(default=False)
    needs_check: Mapped[bool] = mapped_column(default=False)
    # Dateiname des Fotos (relativ zum Fotoordner), leer = kein Foto
    photo: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
