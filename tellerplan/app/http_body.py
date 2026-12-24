"""Antworten aus dem Netz vollständig, aber mit Größengrenze lesen.

`StreamReader.read(n)` von aiohttp liefert nur, was gerade angekommen ist, höchstens n
Bytes. Eine größere Antwort käme so abgeschnitten an (Befund B4 in Version-0.8.0).
"""

from typing import Protocol


class ByteStream(Protocol):
    """Was gelesen wird; erfüllt von `aiohttp.StreamReader`."""

    async def read(self, n: int = -1, /) -> bytes: ...


async def read_limited(stream: ByteStream, max_bytes: int) -> bytes | None:
    """Der ganze Inhalt; None, wenn er größer als `max_bytes` ist."""
    content = bytearray()
    while chunk := await stream.read(max_bytes + 1 - len(content)):
        content += chunk
        if len(content) > max_bytes:
            return None
    return bytes(content)
