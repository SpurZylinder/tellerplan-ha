"""Kellerinventar einspielen: `inventar.json` mit Fotoordner oder ein ZIP aus dem Export.

Aufruf in tellerplan/app (mehrfach ausführbar, Upsert per ID):

    python -m scripts.import_inventory ../../lager/data/inventar.json
    python -m scripts.import_inventory kellerinventar-2026-11-29.zip

Bei einer JSON-Datei liegen die Fotos im Ordner daneben (`fotos/<name>.jpg`, wie im
Export aus dem Claude-Artifact). Bei einem Fehler wird nichts geschrieben.
"""

import argparse
import sys
from pathlib import Path

from db import create_db_engine, create_session_factory
from migrate import upgrade_to_head
from modules.inventory.archive import Archive, import_archive, parse_json, read_archive
from modules.inventory.exchange import PHOTO_FOLDER, PHOTO_PATTERN, Counts, InventoryFileError
from settings import get_settings


def load(path: Path) -> Archive:
    content = path.read_bytes()
    if path.suffix.lower() == ".zip":
        return read_archive(content)
    photos: dict[str, bytes] = {}
    folder = path.parent / PHOTO_FOLDER
    if folder.is_dir():
        for photo in folder.iterdir():
            if PHOTO_PATTERN.match(f"{PHOTO_FOLDER}/{photo.name}"):
                photos[photo.name] = photo.read_bytes()
    return Archive(document=parse_json(content), photos=photos)


def describe(kind: str, counts: Counts) -> str:
    return f"{kind}: {counts.created} neu, {counts.updated} geändert, {counts.unchanged} gleich"


def main() -> int:
    parser = argparse.ArgumentParser(description="Kellerinventar einspielen")
    parser.add_argument("file", type=Path, help="inventar.json oder ZIP aus dem Export")
    arguments = parser.parse_args()

    settings = get_settings()
    upgrade_to_head(settings)
    engine = create_db_engine(settings)
    try:
        with create_session_factory(engine)() as session:
            result = import_archive(session, load(arguments.file), settings.inventory_photo_dir)
            session.commit()
    except InventoryFileError as error:
        print("Nicht eingespielt:", *error.problems, sep="\n  ", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(describe("Regale", result.shelves))
    print(describe("Kisten", result.boxes))
    print(describe("Objekte", result.items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
