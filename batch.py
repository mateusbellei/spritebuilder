"""Validate an import plan without touching the client."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from things1098 import KINDS, Object


@dataclass
class Entry:
    name: str
    kind: str
    number: int
    template: Object
    image: Image.Image
    times: list[int] | None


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
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Esperada lista JSON não vazia")
    last = catalog.last.copy()
    entries = {}
    required = {"name", "kind", "template", "png"}
    for index, row in enumerate(rows, 1):
        if (
            not isinstance(row, dict)
            or not required <= row.keys()
            or row.keys() - required - {"ms"}
        ):
            raise ValueError(f"Campos inválidos na entrada {index}")
        name, kind = row["name"], row["kind"]
        if (
            not isinstance(name, str)
            or not re.fullmatch("[a-zA-Z_][a-zA-Z_0-9]*", name)
            or name in entries
        ):
            raise ValueError(f"Nome inválido ou repetido: {name}")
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
        image = load_png(path.parent / row["png"], obj)
        entries[name] = Entry(name, kind, last[kind], obj, image, times)
    return list(entries.values())
