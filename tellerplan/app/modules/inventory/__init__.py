"""Kellerinventar: in welchem Regal, welcher Kiste und welcher Unterbox etwas liegt.

Hängt von keinem anderen Fachmodul ab. Die Anbindung des Vorrats im Regal an
Lebensmittel und Einkaufsliste kommt erst mit 0.12.0 (`foods` ← `inventory` ← `shopping`).
"""

from modules.inventory import models

__all__ = ["models"]
