"""Fachmodule. Abhängigkeitsrichtung:

foods ← nutrition ← recipes ← importers, recipes ← planner, (recipes, planner) ← shopping,
(nutrition, recipes, planner, users) ← diary
Module dürfen auch weiter links stehende Module direkt nutzen, nie umgekehrt.
users: bekannte Benutzer aus Home Assistant, hängt von keinem Fachmodul ab
inventory: Kellerinventar (Regale, Kisten, Gegenstände), hängt von keinem Fachmodul ab

Der Import der Untermodule registriert ihre Modelle an `db.Base.metadata`
(wichtig für Alembic-Autogenerate).
"""

from modules import diary, foods, importers, inventory, nutrition, planner, recipes, users

__all__ = [
    "diary",
    "foods",
    "importers",
    "inventory",
    "nutrition",
    "planner",
    "recipes",
    "users",
]
