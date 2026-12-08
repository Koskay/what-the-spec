"""Publish complete project files, including when a build or review is interrupted."""

from pathlib import Path
from tempfile import NamedTemporaryFile


def write_text_atomic(destination, text):
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent, delete=False) as output:
            tmp = Path(output.name)
            output.write(text)
        tmp.replace(destination)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
