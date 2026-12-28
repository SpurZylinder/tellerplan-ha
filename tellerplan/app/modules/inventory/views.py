"""Lesesicht auf das Kellerinventar: Baum je Kiste, Weg zu einem Gegenstand, Suche.

Der Bestand ist klein (wenige hundert Einträge); er wird für eine Seite einmal ganz
geladen und im Speicher ausgewertet.

Suche: Groß/klein und Akzente spielen keine Rolle („kuhl“ und „kühl“ finden
„Kühlakkus“), die Umschrift auch nicht („kuehl“). Durchsucht werden Name und Notiz der
Gegenstände sowie Kürzel, Name und Standort von Kisten und Regalen. Trifft die Suche
eine Kiste oder ein Regal, gilt ihr ganzer Inhalt als Treffer; trifft sie eine Unterbox,
wird deren Inhalt mit angezeigt.
"""

import unicodedata
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from modules.inventory.models import StorageBox, StorageItem, StorageShelf
from modules.inventory.service import TRANSLITERATION

PATH_SEPARATOR = " › "
# Einrückung verschachtelter Behälter in einer Auswahlliste (Geviertleerzeichen)
INDENT = "\u2003"


@dataclass
class Node:
    """Ein Gegenstand mit allem, was in ihm liegt."""

    item: StorageItem
    children: list[Node] = field(default_factory=list)

    @property
    def is_container(self) -> bool:
        return bool(self.children)


@dataclass(frozen=True)
class BoxSummary:
    box: StorageBox
    item_count: int
    quantity: int
    tree: list[Node]


@dataclass(frozen=True)
class ShelfGroup:
    """Ein Regal (oder „ohne Regal“) mit seinen Kisten und dem, was direkt darin steht."""

    shelf: StorageShelf | None
    boxes: list[BoxSummary]
    items: list[Node]
    # Alles direkt im Regal, Unterboxen mitgezählt (wie bei `BoxSummary`)
    item_count: int = 0
    quantity: int = 0


@dataclass(frozen=True)
class Hit:
    """Ein Treffer: der Gegenstand, sein Weg und, bei einer Unterbox, ihr Inhalt."""

    node: Node
    path: list[str]
    box: StorageBox | None
    shelf: StorageShelf | None


@dataclass
class Inventory:
    shelves: dict[str, StorageShelf]
    boxes: dict[str, StorageBox]
    items: dict[str, StorageItem]
    nodes: dict[str, Node]

    def roots_in_box(self, box_id: str) -> list[Node]:
        return self._roots(lambda item: item.box_id == box_id)

    def roots_on_shelf(self, shelf_id: str) -> list[Node]:
        return self._roots(lambda item: item.shelf_id == shelf_id)

    def boxes_on_shelf(self, shelf_id: str | None) -> list[StorageBox]:
        return [box for box in self.boxes.values() if box.shelf_id == shelf_id]

    def items_on_shelf(self, shelf_id: str) -> list[StorageItem]:
        return [item for item in self.items.values() if item.shelf_id == shelf_id]

    def summary(self, box: StorageBox) -> BoxSummary:
        contents = [item for item in self.items.values() if item.box_id == box.id]
        return BoxSummary(
            box=box,
            item_count=len(contents),
            quantity=sum(item.quantity for item in contents),
            tree=self.roots_in_box(box.id),
        )

    def path(self, item: StorageItem) -> list[str]:
        """Regal › Kiste › Unterbox › … › Gegenstand, als Beschriftungen."""
        chain: list[str] = []
        current: StorageItem | None = item
        while current is not None:
            chain.append(current.name)
            current = self.items.get(current.parent_id) if current.parent_id else None
        box = self.boxes.get(item.box_id) if item.box_id else None
        shelf_id = box.shelf_id if box is not None else item.shelf_id
        shelf = self.shelves.get(shelf_id) if shelf_id else None
        if box is not None:
            chain.append(_label(box.code, box.name))
        if shelf is not None:
            chain.append(_label(shelf.code, shelf.name))
        return list(reversed(chain))

    def place_of(self, item: StorageItem) -> tuple[StorageBox | None, StorageShelf | None]:
        box = self.boxes.get(item.box_id) if item.box_id else None
        shelf_id = box.shelf_id if box is not None else item.shelf_id
        return box, self.shelves.get(shelf_id) if shelf_id else None

    def _roots(self, belongs: Callable[[StorageItem], bool]) -> list[Node]:
        roots = [
            self.nodes[item.id]
            for item in self.items.values()
            if belongs(item) and item.parent_id is None
        ]
        return sorted(roots, key=_node_key)


def load_inventory(session: Session) -> Inventory:
    shelves = {shelf.id: shelf for shelf in session.scalars(select(StorageShelf))}
    boxes = {box.id: box for box in session.scalars(select(StorageBox))}
    items = {item.id: item for item in session.scalars(select(StorageItem))}
    nodes = {item_id: Node(item) for item_id, item in items.items()}
    children: dict[str, list[Node]] = defaultdict(list)
    for item in items.values():
        if item.parent_id is not None and item.parent_id in nodes:
            children[item.parent_id].append(nodes[item.id])
    for parent_id, kids in children.items():
        nodes[parent_id].children = sorted(kids, key=_node_key)
    return Inventory(shelves=shelves, boxes=boxes, items=items, nodes=nodes)


def overview(inventory: Inventory) -> list[ShelfGroup]:
    """Alle Regale nach Kürzel mit ihren Kisten, am Ende die Kisten ohne Regal."""
    groups = [
        _shelf_group(inventory, shelf) for shelf in _by_code(list(inventory.shelves.values()))
    ]
    loose = _by_code(inventory.boxes_on_shelf(None))
    if loose:
        groups.append(
            ShelfGroup(shelf=None, boxes=[inventory.summary(box) for box in loose], items=[])
        )
    return groups


def _shelf_group(inventory: Inventory, shelf: StorageShelf) -> ShelfGroup:
    contents = inventory.items_on_shelf(shelf.id)
    return ShelfGroup(
        shelf=shelf,
        boxes=[inventory.summary(box) for box in _by_code(inventory.boxes_on_shelf(shelf.id))],
        items=inventory.roots_on_shelf(shelf.id),
        item_count=len(contents),
        quantity=sum(item.quantity for item in contents),
    )


def find(
    inventory: Inventory,
    query: str = "",
    box_id: str | None = None,
    needs_check: bool = False,
) -> list[Hit]:
    """Treffer für Suche und Filter, nach Weg sortiert.

    Ohne Suchbegriff liefert sie alle Gegenstände, die die Filter erfüllen. Mit
    Suchbegriff nur die äußersten Treffer: Liegt ein Treffer in einer Unterbox, die
    selbst trifft, erscheint er in deren Inhalt statt doppelt.
    """
    needle = normalize(query)
    matching = {
        item.id
        for item in inventory.items.values()
        if (box_id is None or item.box_id == box_id)
        and (not needs_check or item.needs_check)
        and (not needle or _item_matches(inventory, item, needle))
    }
    hits = []
    for item_id in matching:
        item = inventory.items[item_id]
        if needle and _has_matching_ancestor(inventory, item, matching):
            continue
        box, shelf = inventory.place_of(item)
        hits.append(
            Hit(node=inventory.nodes[item_id], path=inventory.path(item), box=box, shelf=shelf)
        )
    return sorted(hits, key=lambda hit: [normalize(part) for part in hit.path])


# --- Auswahllisten für Formulare -----------------------------------------------------

BOX_KEY = "kiste"
SHELF_KEY = "regal"


@dataclass(frozen=True)
class Choice:
    value: str
    label: str


def place_key(box_id: str | None, shelf_id: str | None) -> str:
    """Ort als ein Formularwert: „kiste:k01“ oder „regal:r01“."""
    return f"{BOX_KEY}:{box_id}" if box_id else f"{SHELF_KEY}:{shelf_id}" if shelf_id else ""


def parse_place_key(value: str) -> tuple[str | None, str | None]:
    """(box_id, shelf_id) aus „kiste:k01“ bzw. „regal:r01“; sonst (None, None)."""
    kind, _, record_id = value.partition(":")
    if kind == BOX_KEY and record_id:
        return record_id, None
    if kind == SHELF_KEY and record_id:
        return None, record_id
    return None, None


def place_choices(inventory: Inventory) -> tuple[list[Choice], list[Choice]]:
    """Kisten und Regale für die Auswahl „Ort“, je nach Kürzel."""
    boxes = [
        Choice(place_key(box.id, None), _label(box.code, box.name))
        for box in _by_code(list(inventory.boxes.values()))
    ]
    shelves = [
        Choice(place_key(None, shelf.id), _label(shelf.code, shelf.name))
        for shelf in _by_code(list(inventory.shelves.values()))
    ]
    return boxes, shelves


def container_choices(
    inventory: Inventory, place: str, exclude: str | None = None, keep: str | None = None
) -> list[Choice]:
    """Unterboxen an einem Ort, eingerückt nach Tiefe; ohne `exclude` und dessen Inhalt.

    Angeboten werden nur Gegenstände, in denen schon etwas liegt, dazu `keep` (der
    gewählte Behälter, z. B. bei „+ Gegenstand hinein“). Sonst wäre die Liste so lang
    wie die Kiste.
    """
    box_id, shelf_id = parse_place_key(place)
    if box_id is not None:
        roots = inventory.roots_in_box(box_id)
    elif shelf_id is not None:
        roots = inventory.roots_on_shelf(shelf_id)
    else:
        return []
    choices: list[Choice] = []

    def walk(nodes: list[Node], depth: int) -> None:
        for node in nodes:
            if node.item.id == exclude:
                continue  # weder er selbst noch sein Inhalt
            if node.children or node.item.id == keep:
                choices.append(Choice(node.item.id, INDENT * depth + node.item.name))
                walk(node.children, depth + 1)

    walk(roots, 0)
    return choices


# --- Vergleich ohne Akzente -----------------------------------------------------------


def normalize(text: str) -> str:
    """Klein, ohne Akzente: „Kühlakkus“ → „kuhlakkus“."""
    return _folded(text, transliterate=False)[0]


def match_span(text: str, query: str) -> tuple[int, int] | None:
    """Stelle des Suchbegriffs in `text` (Indizes im Original) oder None."""
    needle = normalize(query)
    if not needle:
        return None
    for transliterate in (False, True):
        folded, origin = _folded(text, transliterate)
        start = folded.find(needle)
        if start >= 0:
            return origin[start], origin[start + len(needle) - 1] + 1
    return None


def matches(text: str, query: str) -> bool:
    return match_span(text, query) is not None


def _folded(text: str, transliterate: bool) -> tuple[str, list[int]]:
    """Gefalteter Text und je Zeichen der Index im Original (für die Hervorhebung)."""
    characters: list[str] = []
    origin: list[int] = []
    for index, char in enumerate(text):
        lowered = char.casefold()
        if transliterate:
            lowered = "".join(TRANSLITERATION.get(part, part) for part in lowered)
        decomposed = unicodedata.normalize("NFD", lowered)
        for part in decomposed:
            if not unicodedata.combining(part):
                characters.append(part)
                origin.append(index)
    return "".join(characters), origin


def _item_matches(inventory: Inventory, item: StorageItem, needle: str) -> bool:
    box, shelf = inventory.place_of(item)
    texts = [item.name, item.note]
    for place in (box, shelf):
        if place is not None:
            texts += [place.code, place.name, place.location]
    return any(matches(text, needle) for text in texts if text)


def _has_matching_ancestor(inventory: Inventory, item: StorageItem, matching: set[str]) -> bool:
    parent_id = item.parent_id
    while parent_id is not None:
        if parent_id in matching:
            return True
        parent = inventory.items.get(parent_id)
        parent_id = parent.parent_id if parent is not None else None
    return False


def _label(code: str, name: str) -> str:
    return f"{code} {name}".strip()


def _node_key(node: Node) -> str:
    return normalize(node.item.name)


def _by_code[T: (StorageBox, StorageShelf)](records: list[T]) -> list[T]:
    return sorted(records, key=lambda record: normalize(record.code))
