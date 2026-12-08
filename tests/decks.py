"""The deck.json of a .pdeck file, read or changed, for the tests that
build damaged or older deck files."""

import io
import json
import zipfile


def deck_json(data: bytes) -> dict:
    """The parsed deck.json of a .pdeck file."""
    return json.loads(zipfile.ZipFile(io.BytesIO(data)).read("deck.json"))


def with_deck_json(data: bytes, change, assets: bool = True) -> bytes:
    """The .pdeck file `data` with its deck.json changed. `change(raw)`
    edits the parsed JSON in place, or returns the text to write instead.
    Every other entry of the zip is kept, unless `assets` is false."""
    src, out = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for info in src.infolist():
            if info.filename == "deck.json":
                raw = json.loads(src.read(info))
                got = change(raw)
                z.writestr(info.filename, (got if got is not None else json.dumps(raw)).encode())
            elif assets:
                z.writestr(info.filename, src.read(info))
    return out.getvalue()
