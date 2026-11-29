"""Sicherung des Kellerinventars als ZIP: `inventar.json` und die Fotos unter `fotos/`.

Dasselbe Archiv dient als Export (Backup) und als Import. `inventar.json` und `fotos/`
dürfen ganz oben oder gemeinsam in einem Ordner liegen (gepackter Ordner). Beim Lesen gelten Grenzen
gegen versehentlich gewählte oder präparierte Dateien: höchstens `MAX_ENTRIES` Einträge,
entpackt höchstens `MAX_UNPACKED_BYTES`, Fotos nur als JPEG mit gültigem Namen. Andere
Dateien im Archiv werden ignoriert, Pfade daraus nie zum Schreiben benutzt.
"""

import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from files import write_bytes_atomic
from modules.inventory.exchange import (
    PHOTO_FOLDER,
    PHOTO_PATTERN,
    ImportResult,
    InventoryFileError,
    import_document,
    parse_document,
)

DOCUMENT_NAME = "inventar.json"
MAX_ENTRIES = 2000
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
JPEG_START = b"\xff\xd8\xff"
MACOS_FOLDER = "__MACOSX/"


@dataclass(frozen=True)
class Archive:
    document: object  # noch ungeprüft, siehe exchange.parse_document
    photos: dict[str, bytes]  # Dateiname ohne Ordner → Inhalt


def import_archive(session: Session, archive: Archive, photo_dir: Path) -> ImportResult:
    """Prüft und spielt ein Archiv ein: erst alles prüfen, dann Datenbank, dann Fotos.

    Die Sitzung committet der Aufrufer. Fotos landen erst nach erfolgreicher Prüfung im
    Fotoordner; ein Foto ohne Datenbankeintrag schadet nicht.
    """
    document = parse_document(archive.document)
    missing = missing_photos(document.photo_names(), set(archive.photos), photo_dir)
    if missing:
        raise InventoryFileError([f"Foto fehlt: {name}" for name in missing])
    result = import_document(session, document)
    store_photos(photo_dir, archive.photos)
    return result


def build_archive(document: dict[str, Any], photo_dir: Path) -> bytes:
    """ZIP aus dem Export und den Fotos, die es im Fotoordner gibt."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        text = json.dumps(document, ensure_ascii=False, indent=2)
        archive.writestr(DOCUMENT_NAME, text)
        for item in document["objekte"]:
            match = PHOTO_PATTERN.match(item["foto"])
            photo = photo_dir / match.group(1) if match else None
            if photo is not None and photo.is_file():
                # JPEG ist schon gepackt
                archive.write(photo, item["foto"], compress_type=zipfile.ZIP_STORED)
    return buffer.getvalue()


def read_archive(content: bytes) -> Archive:
    """Liest `inventar.json` und die Fotos aus einem ZIP."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as error:
        raise InventoryFileError(["Die Datei ist kein gültiges ZIP-Archiv."]) from error
    with archive:
        entries = archive.infolist()
        _check_limits(entries)
        base = _base_folder([entry.filename for entry in entries])
        document = parse_json(archive.read(base + DOCUMENT_NAME))
        photos: dict[str, bytes] = {}
        problems: list[str] = []
        for entry in entries:
            if not entry.filename.startswith(base) or entry.is_dir():
                continue
            match = PHOTO_PATTERN.match(entry.filename.removeprefix(base))
            if match is None:
                continue
            data = archive.read(entry)
            if not data.startswith(JPEG_START):
                problems.append(f"„{entry.filename}“ ist kein JPEG.")
                continue
            photos[match.group(1)] = data
    if problems:
        raise InventoryFileError(problems)
    return Archive(document=document, photos=photos)


def _base_folder(names: list[str]) -> str:
    """Ordner mit `inventar.json`: ganz oben („“) oder genau ein Ordner („data/“).

    Wer unter Windows oder macOS einen Ordner packt, bekommt dessen Namen vor jedem
    Eintrag; der Ordner `__MACOSX` von macOS enthält nur Zusatzdaten.
    """
    candidates = [
        name
        for name in names
        if name.rsplit("/", 1)[-1] == DOCUMENT_NAME
        and name.count("/") <= 1
        and not name.startswith(MACOS_FOLDER)
    ]
    if not candidates:
        raise InventoryFileError(
            [f"Im Archiv fehlt „{DOCUMENT_NAME}“ (ganz oben oder in einem Ordner)."]
        )
    if len(candidates) > 1:
        found = ", ".join(sorted(candidates))
        raise InventoryFileError([f"Im Archiv liegt „{DOCUMENT_NAME}“ mehrfach: {found}."])
    return candidates[0].removesuffix(DOCUMENT_NAME)


def parse_json(content: bytes) -> object:
    try:
        return json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InventoryFileError([f"„{DOCUMENT_NAME}“ ist kein gültiges JSON."]) from error


def missing_photos(photo_names: list[str], available: set[str], photo_dir: Path) -> list[str]:
    """Fotos, auf die die Datei zeigt, die es aber weder im Archiv noch in Tellerplan gibt."""
    return sorted(
        f"{PHOTO_FOLDER}/{name}"
        for name in set(photo_names)
        if name not in available and not (photo_dir / name).is_file()
    )


def store_photos(photo_dir: Path, photos: dict[str, bytes]) -> None:
    """Schreibt die Fotos in den Fotoordner; vorhandene gleichen Namens werden ersetzt."""
    photo_dir.mkdir(parents=True, exist_ok=True)
    for name, data in photos.items():
        if PHOTO_PATTERN.match(f"{PHOTO_FOLDER}/{name}") is None:
            raise ValueError(f"Ungültiger Fotoname: {name}")
        write_bytes_atomic(photo_dir / name, data)


def _check_limits(entries: list[zipfile.ZipInfo]) -> None:
    if len(entries) > MAX_ENTRIES:
        raise InventoryFileError([f"Das Archiv hat mehr als {MAX_ENTRIES} Einträge."])
    unpacked = sum(entry.file_size for entry in entries)
    if unpacked > MAX_UNPACKED_BYTES:
        limit = MAX_UNPACKED_BYTES // (1024 * 1024)
        raise InventoryFileError([f"Das Archiv ist entpackt größer als {limit} MB."])
