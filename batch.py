"""Validate an import plan without touching the client."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from studio1098.author import author
from things1098 import KINDS, Object


@dataclass
class Entry:
    name: str
    kind: str
    number: int
    template: Object
    image: Image.Image
    times: list[int] | None
    record: bytes | None = None


def lookup(catalog, kind, number):
    if (
        kind not in KINDS[1:]
        or type(number) is not int
        or (kind, number) not in catalog.objects
    ):
        raise ValueError(f"Modelo inválido: {kind} {number}")
    return catalog.objects[kind, number]


def load_png(path: Path, obj):
    size, cells = obj.layout()
    with Image.open(path, formats=["PNG"]) as src:
        if src.size != size or src.n_frames != 1 or src.mode != "RGBA":
            raise ValueError(
                f"{path}: esperado PNG RGBA estático {size}, recebido {src.mode} {src.size}"
            )
        image = src.copy()
    alpha = image.getchannel("A")
    if not alpha.getbbox():
        raise ValueError(f"{path}: folha vazia")
    for x, y in cells:
        alpha.paste(0, (x, y, x + 32, y + 32))
    if alpha.getbbox():
        raise ValueError(f"{path}: pixels fora das células do modelo")
    # SPR drops color channels of fully transparent pixels.
    image.paste(
        (0, 0, 0, 0), mask=image.getchannel("A").point(lambda a: 255 if a == 0 else 0)
    )
    return image


def plan(catalog, path):
    return prepare(
        catalog, json.loads(path.read_text(encoding="utf-8-sig")), path.parent
    )


def prepare(catalog, rows, folder):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Esperada lista JSON não vazia")
    last = catalog.last.copy()
    entries = {}
    required = {"name", "kind", "png"}
    for index, row in enumerate(rows, 1):
        if (
            not isinstance(row, dict)
            or not required <= row.keys()
            or row.keys() - required - {"ms", "layout", "template"}
            or ("template" in row) == ("layout" in row)
        ):
            raise ValueError(f"Campos inválidos na entrada {index}")
        name, kind = row["name"], row["kind"]
        if (
            not isinstance(name, str)
            or not re.fullmatch("[a-zA-Z_][a-zA-Z_0-9]*", name)
            or name in entries
        ):
            raise ValueError(f"Nome inválido ou repetido: {name}")
        record = None
        if "layout" in row:
            obj, record = author(kind, row["layout"])
        else:
            obj = lookup(catalog, kind, row["template"])
        last[kind] += 1
        if last[kind] > 65535:
            raise ValueError(f"Sem IDs para {kind}")
        frames = sum(g.shape[-1] for g in obj.groups if g.timing)
        times = row.get("ms")
        if "ms" in row and (
            not frames
            or not isinstance(times, list)
            or len(times) != frames
            or any(type(t) is not int or not 1 <= t <= 60000 for t in times)
        ):
            raise ValueError(
                f"{name}: esperadas {frames} durações em ms (1..60000), omita ms para poses estáticas"
            )
        if not isinstance(row["png"], str):
            raise ValueError(f"{name}: informe um caminho PNG")
        image = load_png(folder / row["png"], obj)
        entries[name] = Entry(name, kind, last[kind], obj, image, times, record)
    return list(entries.values())


def scan(catalog, folder, output):
    """Create a reviewed-later manifest from Object Builder file names."""
    import os

    if not folder.is_dir():
        raise ValueError(f"Pasta inválida: {folder}")
    rows = []
    skipped = {}
    names = set()
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() != ".png" or not path.is_file():
            continue
        relative = path.relative_to(folder).as_posix()
        match = re.fullmatch(
            r"(outfit|effect|missile)_(?:\w+_)?([0-9]+)_?", path.stem.lower()
        )
        if not match:
            skipped[relative] = "nome sem categoria e ID"
            continue
        kind, number = match.groups()
        try:
            obj = lookup(catalog, kind, int(number))
            load_png(path, obj)
        except (OSError, ValueError) as exc:
            skipped[relative] = str(exc)
            continue
        name = re.sub("[^a-z0-9_]", "_", path.stem.lower()).rstrip("_")
        if name in names:
            skipped[relative] = "nome repetido"
            continue
        names.add(name)
        try:
            png = Path(os.path.relpath(path, output.parent))
        except ValueError:  # Windows volumes
            png = path.resolve()
        rows.append(
            dict(name=name, kind=kind, template=int(number), png=png.as_posix())
        )
    if rows:
        with output.open("x", encoding="utf-8") as stream:
            json.dump(rows, stream, indent=2, ensure_ascii=False)
    return {"included": len(rows), "skipped": skipped}
