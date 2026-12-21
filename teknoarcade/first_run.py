"""A game's first-start settings (data/first-run.yaml): what a cabinet's operator sets once, such as
the wheel calibration, written into the game's own copy before the loader starts it."""

import re
from pathlib import Path

from .launcher import load_data


def rawthrills_checksum(text: str) -> str:
    """The text with its last `checksum=` line recomputed: the sum of the bytes above 0x20 before it."""
    head, sep, _ = text.rpartition("checksum=")
    if not sep:
        return text
    eol = "\r\n" if "\r\n" in text else "\n"  # the file's own line ends
    return f"{head}checksum=0x{sum(b for b in head.encode('latin-1') if b > 0x20) & 0xffffffff:08x}{eol}"


def _value(text: str, key: str) -> str | None:
    m = re.search(rf"^[ \t]*{re.escape(key)}[ \t]*=[ \t]*(\S*)", text, re.M)
    return m.group(1) if m else None


def files(game_dir: Path, game_id: str) -> dict[str, bytes]:
    """{settings file: its new bytes (the file's own single-byte encoding, so the checksum holds)} for the game's first start, {} when there is nothing to change."""
    entry = (load_data("first-run.yaml") or {}).get(game_id)
    if not entry:
        return {}
    path = game_dir / entry["file"]
    if not path.is_file():
        return {}
    text = path.read_bytes().decode("latin-1")  # as is: CRLF line ends stay
    if any((_value(text, k) or "").lower() == str(v).lower() for k, v in (entry.get("unless") or {}).items()):
        return {}
    new = text
    for key, value in entry["set"].items():
        # set or commented out (`; key=default`): only keys the file already names
        line = f"{key}={value}"  # a function: a backslash in the value stays literal
        new = re.sub(rf"^[ \t]*;?[ \t]*{re.escape(key)}[ \t]*=[^\r\n]*", lambda m: line, new, count=1, flags=re.M)
    if new == text:
        return {}
    if entry.get("checksum") == "rawthrills":
        new = rawthrills_checksum(new)
    return {str(path): new.encode("latin-1")}
