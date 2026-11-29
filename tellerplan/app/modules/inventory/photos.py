"""Fotos des Kellerinventars: hochgeladenes Bild prüfen, drehen, verkleinern, ablegen.

Das iPhone speichert die Ausrichtung nur als EXIF-Angabe; das Bild wird darum zuerst
so gedreht, wie es aufgenommen wurde. Gespeichert wird immer ein JPEG ohne Metadaten
(kein Ort, kein Gerät), lange Seite höchstens `max_px` (Option `inventory_photo_max_px`).
Dateiname ist die ID des Gegenstands: `<id>.jpg`.
"""

import io
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from files import write_bytes_atomic

JPEG_QUALITY = 85
# Schutz vor riesigen Bildern (Dekompressionsbombe); ein iPhone-Foto hat etwa 24 MP
MAX_SOURCE_PIXELS = 80_000_000
PHOTO_SUFFIX = ".jpg"


class PhotoError(ValueError):
    """Das hochgeladene Bild lässt sich nicht verwenden; die Meldung ist für die Oberfläche."""


def prepare_photo(content: bytes, max_px: int) -> bytes:
    """Gedrehtes, verkleinertes JPEG aus einem hochgeladenen Bild."""
    try:
        with Image.open(io.BytesIO(content)) as image:
            width, height = image.size
            if width * height > MAX_SOURCE_PIXELS:
                raise PhotoError("Das Bild ist zu groß.")
            upright = ImageOps.exif_transpose(image)
            upright = upright.convert("RGB")
            upright.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            upright.save(buffer, "JPEG", quality=JPEG_QUALITY, optimize=True)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as error:
        raise PhotoError("Das Bild konnte nicht gelesen werden, bitte ein Foto wählen.") from error
    return buffer.getvalue()


def photo_name(item_id: str) -> str:
    return f"{item_id}{PHOTO_SUFFIX}"


def save_photo(photo_dir: Path, item_id: str, jpeg: bytes) -> str:
    """Legt das Foto ab und liefert den Dateinamen für `StorageItem.photo`."""
    photo_dir.mkdir(parents=True, exist_ok=True)
    name = photo_name(item_id)
    write_bytes_atomic(photo_dir / name, jpeg)
    return name


def delete_photo(photo_dir: Path, name: str) -> None:
    if name:
        (photo_dir / name).unlink(missing_ok=True)
